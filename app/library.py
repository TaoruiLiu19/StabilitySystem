"""Local, explicitly saved project revisions and vehicle-only presets."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3
from uuid import uuid4

from .project_file import check_project

VEHICLE_KEYS = frozenset("""
column_count explicit_layout m2_t d_m H2_m H0_m n a_m b_m column_gaps_m suspension_limit_kN
Nmax_kN D_mm hyd_c hyd_lambda dmin_m s_tyre_m mode n1 n2 manual mp_xA mp_xB mp_xC mp_yA mp_yB mp_yC
suspension_grid circuit_count circuit_springs circuit_suspension_limits_kN
collapse_enabled collapse_gap_mm collapse_stop_limit_kN collapse_stop_grid collapse_stop_properties
collapse_stop_stiffness_kN_mm trailer_outline_enabled trailer_outline_width_m trailer_front_overhang_m
trailer_rear_overhang_m q_tyre Kp_mm_per_kN tyre_rated_kN acc_on p0_MPa V0_L i_acc Mj_kNm r_m
beam_e_mpa beam_i_mm4 beam_positive_limit beam_negative_limit beam_shear_limit beam_deflection_limit
case_vehicle_source vehicle_name
""".split())


class Library:
    def __init__(self, directory):
        self.directory = Path(directory)

    def _connect(self):
        self.directory.mkdir(parents=True,exist_ok=True)
        db = sqlite3.connect(self.directory/'library.sqlite3')
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS records (
                   id TEXT PRIMARY KEY, kind TEXT, title TEXT, revision TEXT, created TEXT,
                   training INTEGER, details TEXT, payload TEXT)""")
        return db

    def list(self):
        with closing(self._connect()) as db:
            rows = db.execute("""SELECT id,kind,title,revision,created,training,details
                                 FROM records ORDER BY rowid DESC""")
            return {'records':[dict(row) for row in rows],'vehicle_keys':sorted(VEHICLE_KEYS)}

    def add(self, kind, title, model):
        if kind not in ('vehicle','project') or not isinstance(title,str) or not 1<=len(title.strip())<=100:
            raise ValueError('请填写 1 至 100 字的车型或工程名称')
        check_project(model)
        data = model
        if kind=='vehicle':
            data = {k:model[k] for k in VEHICLE_KEYS if k in model}
            for key in ('n','a_m','m2_t'):
                try:
                    value = float(data[key])
                    if isinstance(data[key],bool) or not 0<value<float('inf') or (key=='n' and not value.is_integer()):
                        raise ValueError
                except (KeyError,ValueError,TypeError,OverflowError):
                    raise ValueError('保存车型前请填好轴数、轴距和挂车质量') from None
        details = f"{model.get('n','—')} 轴 · 轴距 {model.get('a_m','—')} m · {model.get('column_count','2纵列')}"
        note = model.get('case_vehicle_source' if kind=='vehicle' else 'case_section')
        if note:
            details += ' · '+str(note)
        record = (uuid4().hex,kind,title.strip(),str(model.get('case_revision') or ''),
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
            check_project(result['model'])
            return result

    def remove(self, key):
        with closing(self._connect()) as db, db:
            db.execute('DELETE FROM records WHERE id=?',(key,))
