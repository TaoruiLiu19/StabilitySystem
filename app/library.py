"""Local, explicitly saved project revisions and vehicle-only presets."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import json
import math
import sqlite3
import threading
import time
from weakref import WeakValueDictionary
from uuid import uuid4

from .core.calibration import CURVE_KEYS, parse_calibration
from .core.hydraulic_layout import circuit_groups
from .core.multicircuit import parse_interconnects
from .project_file import check_editable_project, editor_model, project_snapshot
from .vehicle_reference_seed import REFERENCE_TRAILERS, SEED_MARKER, SEED_SOURCE

VEHICLE_KEYS = frozenset("""
column_count explicit_layout m2_t d_m H2_m H0_m n a_m b_m column_gaps_m suspension_limit_kN
Nmax_kN D_mm hyd_c hyd_lambda dmin_m s_tyre_m mode n1 n2 manual mp_xA mp_xB mp_xC mp_yA mp_yB mp_yC
suspension_grid circuit_count circuit_springs circuit_suspension_limits_kN
collapse_enabled collapse_gap_mm collapse_stop_limit_kN collapse_stop_grid collapse_stop_properties
collapse_stop_stiffness_kN_mm trailer_outline_enabled trailer_outline_width_m trailer_front_overhang_m
trailer_rear_overhang_m q_tyre Kp_mm_per_kN tyre_rated_kN acc_on p0_MPa V0_L i_acc Mj_kNm r_m
beam_e_mpa beam_i_mm4 beam_positive_limit beam_negative_limit beam_shear_limit beam_deflection_limit
case_vehicle_source vehicle_name tyre_curve hydraulic_pressure_curve accumulator_pv_curve
twin_trailer_enabled twin_left_track_m twin_right_track_m twin_clear_gap_m twin_coupling_vertical_kN_mm
twin_coupling_roll_kNm_per_deg twin_deck_height_mm hydraulic_interconnects
""".split())


LEGACY_VEHICLE_KEYS = frozenset(('vehicle_name','column_count','a_m','b_m','d_m','H0_m',
                                'q_tyre','case_vehicle_source'))
VEHICLE_BASE_KEYS = ('n','a_m','m2_t','d_m','H2_m','H0_m')
LEGACY_TITLE_SUFFIX = '｜旧库参考'
_LOCKS = WeakValueDictionary()
_LOCKS_GUARD = threading.Lock()


def _legacy_reference(row):
    details = str(row['details'] or '')
    return (row['kind']=='vehicle' and row['revision']=='旧库参考'
            and str(row['title'] or '').endswith(LEGACY_TITLE_SUFFIX)
            and ('DajianData.Guache' in details or details.endswith(SEED_SOURCE)))


def _vehicle_info(record, model):
    legacy = _legacy_reference(record)
    keys = LEGACY_VEHICLE_KEYS if legacy else VEHICLE_KEYS
    data = {key:value for key,value in model.items() if key in keys}
    filled = {key for key,value in data.items()
              if value is not None and (not isinstance(value,str) or value.strip())
              and (not isinstance(value,(dict,list)) or value)}
    record.update(vehicle_source='legacy_reference' if legacy else 'personal',
                  filled_vehicle_keys=sorted(filled),
                  missing_vehicle_keys=[key for key in VEHICLE_BASE_KEYS if key not in filled])
    return data


class Library:
    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        # Windows file creation must be serialized only for the same database.
        with _LOCKS_GUARD:
            self._schema_lock = _LOCKS.setdefault(self.directory, threading.Lock())

    def _connect(self) -> sqlite3.Connection:
        self.directory.mkdir(parents=True,exist_ok=True)
        path = self.directory/'library.sqlite3'
        attempt = 0
        while True:
            db = None
            try:
                # Serialize connection setup and the initial schema write:
                # on Windows two connections racing to create/open a brand-new
                # sqlite file can make one fail with "readonly database".
                with self._schema_lock:
                    if not path.exists():
                        path.touch()
                    db = sqlite3.connect(path, timeout=5)
                    db.row_factory = sqlite3.Row
                    db.execute("""CREATE TABLE IF NOT EXISTS records (
                               id TEXT PRIMARY KEY, kind TEXT, title TEXT, revision TEXT, created TEXT,
                               training INTEGER, details TEXT, payload TEXT)""")
                    db.execute('CREATE TABLE IF NOT EXISTS library_seeds (name TEXT PRIMARY KEY)')
                return db
            except (sqlite3.OperationalError, PermissionError) as exc:
                if db is not None:
                    db.close()
                message = str(exc).lower()
                if attempt == 19 or ('readonly' not in message and 'locked' not in message
                                     and not isinstance(exc, PermissionError)):
                    raise
                time.sleep(0.02 * (attempt + 1))
                attempt += 1

    @staticmethod
    def _seed_vehicle_references(db):
        # The common read path must not acquire a SQLite writer lock. The
        # transactional INSERT below still arbitrates between processes.
        if db.execute('SELECT 1 FROM library_seeds WHERE name=?', (SEED_MARKER,)).fetchone():
            return
        with db:
            # Claim this seed once, atomically with its records. Later deletions
            # are respected, and concurrent windows cannot duplicate the entries.
            added = db.execute('INSERT OR IGNORE INTO library_seeds VALUES(?)', (SEED_MARKER,)).rowcount
            if not added:
                return
            existing = {
                row['title'].removesuffix(LEGACY_TITLE_SUFFIX).strip().casefold()
                for row in db.execute(
                    "SELECT kind,title,revision,details FROM records WHERE kind='vehicle' AND revision='旧库参考'"
                )
                if _legacy_reference(row)
            }
            timestamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
            for vehicle in reversed(REFERENCE_TRAILERS):
                if vehicle.vehicle_name.strip().casefold() in existing:
                    continue
                payload = {**vehicle._asdict(), 'case_vehicle_source': SEED_SOURCE}
                details = f'轴距 {vehicle.a_m:g} m · {vehicle.column_count} · {SEED_SOURCE}'
                record = (uuid4().hex, 'vehicle', vehicle.vehicle_name+LEGACY_TITLE_SUFFIX, '旧库参考',
                          timestamp, 0, details, json.dumps(payload,ensure_ascii=False,allow_nan=False))
                db.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?,?)', record)

    def list(self):
        with closing(self._connect()) as db:
            with self._schema_lock:
                self._seed_vehicle_references(db)
            rows = db.execute("""SELECT id,kind,title,revision,created,training,details,
                                        CASE WHEN kind='vehicle' THEN payload END AS payload
                                 FROM records ORDER BY rowid DESC""")
            records = []
            for row in rows:
                record = dict(row)
                payload = record.pop('payload')
                if record['kind']=='vehicle':
                    _vehicle_info(record, json.loads(payload))
                records.append(record)
            return {'records':records,'vehicle_keys':sorted(VEHICLE_KEYS)}

    def add(self, kind, title, model):
        if kind not in ('vehicle','project') or not isinstance(title,str) or not 1<=len(title.strip())<=100:
            raise ValueError('请填写 1 至 100 字的车型或工程名称')
        if kind=='project':
            check_editable_project(model)
            data = project_snapshot(model)
        else:
            check_editable_project(model)
            data = {k:model[k] for k in VEHICLE_KEYS if k in model}
            for key in ('n','a_m','m2_t'):
                try:
                    value = float(data[key])
                    if isinstance(data[key],bool) or not 0<value<float('inf') or (key=='n' and not value.is_integer()):
                        raise ValueError
                except (KeyError,ValueError,TypeError,OverflowError):
                    raise ValueError('保存车型前请填好轴数、轴距和挂车质量') from None
            # Coupling dimensions belong to the vehicle; load share and traction do not.
            twin = data.get('twin_trailer_enabled', False)
            if not isinstance(twin, bool):
                raise ValueError('横向拼车选项须为启用或关闭')
            if twin and (str(data.get('column_count')).removesuffix('纵列')!='4' or len(circuit_groups(data))!=6):
                raise ValueError('横向拼车须采用 4 纵列、6 回路')
            dimensions = ('twin_left_track_m','twin_right_track_m','twin_clear_gap_m')
            coupling = ('twin_coupling_vertical_kN_mm','twin_coupling_roll_kNm_per_deg','twin_deck_height_mm')
            for key in (*dimensions, *coupling):
                raw = data.get(key)
                if raw in (None, '') and (not twin or key not in dimensions):
                    continue
                try:
                    if raw is None:
                        raise ValueError
                    value = float(raw)
                    if (isinstance(raw, bool) or not math.isfinite(value) or
                        (key in dimensions and value <= 0) or (key in coupling[:2] and value < 0)):
                        raise ValueError
                except (TypeError, ValueError, OverflowError):
                    raise ValueError('保存车组前请核对纵列间距、连接刚度和车板高差') from None
            if data.get('hydraulic_interconnects'):
                groups = parse_interconnects(data['hydraulic_interconnects'], circuit_groups(data))
                if not isinstance(data['hydraulic_interconnects'],str):
                    data['hydraulic_interconnects'] = ';'.join('-'.join(group) for group in groups if len(group)>1)
            # Validate even disabled optional curves: a saved vehicle can be reused with them enabled.
            checked = parse_calibration(data)
            for key in CURVE_KEYS:
                points = checked[key]
                if points is not None and not isinstance(data[key],str):
                    data[key] = ','.join(f'{x}:{y}' for x,y in points)
        details = f"{model.get('n','—')} 轴 · 轴距 {model.get('a_m','—')} m · {model.get('column_count','2纵列')}"
        note = model.get('case_vehicle_source' if kind=='vehicle' else 'case_section')
        if note:
            details += ' · '+str(note)
        revision = str(model.get('case_revision') or '')
        if kind=='vehicle' and revision=='旧库参考':
            revision = ''
        record = (uuid4().hex,kind,title.strip(),revision,
                  datetime.now(timezone.utc).isoformat(timespec='seconds'),int(bool(model.get('training_case'))),
                  details,json.dumps(data,ensure_ascii=False,allow_nan=False))
        with closing(self._connect()) as db, db:
            db.execute("INSERT INTO records VALUES(?,?,?,?,?,?,?,?)",record)
        return record[0]

    def read(self, key):
        with closing(self._connect()) as db:
            row = db.execute('SELECT * FROM records WHERE id=?',(key,)).fetchone()
            if row is None:
                raise ValueError('记录已不存在，请刷新资料库')
            result = dict(row)
            result['model'] = json.loads(result.pop('payload'))
            if result['kind']=='vehicle':
                result['model'] = _vehicle_info(result, result['model'])
            result['model'] = editor_model(result['model'])
            return result

    def remove(self, key):
        with closing(self._connect()) as db, db:
            db.execute('DELETE FROM records WHERE id=?',(key,))
