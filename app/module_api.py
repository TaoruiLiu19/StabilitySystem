"""One bounded, private calculation session per host. No window or user database."""
from base64 import b64encode
from collections import OrderedDict
from copy import deepcopy
from hashlib import sha256
import json
from threading import RLock

import config
from app import service
from app.drawing_catalog import drawing_catalog_payload, report_drawings, ROAD_DRAWING
from app.project_file import MODEL_FORMAT, MODEL_VERSION, check_project, check_coefficient
from app.vehicle_reference_seed import REFERENCE_TRAILERS, SEED_SOURCE, SEED_MARKER
from backend.export import render


def fingerprint(case):
    encoded = json.dumps(case, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(',', ':'))
    return sha256(encoded.encode()).hexdigest()


def get_version():
    return dict(software=config.APP_VERSION, kernel=config.SOLVER_VERSION,
                database=SEED_MARKER, api=1, project=MODEL_VERSION)


def get_models():
    tables = {k: v for k,v in vars(config).items() if k.startswith('TABLE_') or k=='TERRAIN_DESC'}
    return json.loads(json.dumps(dict(vehicles=[x._asdict() for x in REFERENCE_TRAILERS],
                                     source=SEED_SOURCE, tables=tables, materials=[])))


def migrate_case(case):
    check_project(case)
    check_coefficient(case)
    return dict(deepcopy(case), format=MODEL_FORMAT, schema_version=MODEL_VERSION)


class StabilityAPI:
    get_version = staticmethod(get_version)
    get_models = staticmethod(get_models)
    migrate_case = staticmethod(migrate_case)

    def __init__(self, capacity=8):
        if type(capacity) is not int or capacity < 1:
            raise ValueError('缓存容量必须为正整数')
        self.capacity = capacity
        self._cache = OrderedDict()
        self._lock = RLock()

    def _snapshot(self, case):
        model = deepcopy(case)
        key = fingerprint(model)
        with self._lock:
            if key not in self._cache:
                params, raw = service.calculate_raw(model)
                self._cache[key] = (model, params, raw)
                if len(self._cache)>self.capacity:
                    self._cache.popitem(last=False)
            self._cache.move_to_end(key)
            return self._cache[key]

    def validate_case(self, case):
        try:
            self._snapshot(case)
            return {'valid':True}
        except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
            return {'valid':False,'error':str(exc)}

    def calculate(self, case):
        _, _, raw = self._snapshot(case)
        return json.loads(json.dumps(service.serialize_result(raw),allow_nan=False))

    def get_drawings(self, case):
        results = self._snapshot(case)[2]['results']
        hydraulic = results.get('hydraulic',{})
        catalog = {d['kind']:d for d in drawing_catalog_payload()}
        items = [catalog[d.kind] for d in report_drawings(results)]
        road = catalog[ROAD_DRAWING.kind]
        if hydraulic.get('road_loads'):
            items.append(road)
        route = hydraulic.get('route_sections') or {}
        for index, row in enumerate(route.get('sections',()),1):
            items.append(dict(road, section=index, label=row['name']))
        return items

    def render(self, case, kind, *, circuit=None, section=None):
        model, params, raw = self._snapshot(case)
        return render(model,kind,circuit=circuit,section=section,snapshot=(params,raw))

    def export_drawing(self, case, kind, format='png', circuit=None, section=None):
        if format not in ('png','dxf') or kind not in {d['kind'] for d in drawing_catalog_payload()}:
            raise ValueError('图纸类型或格式无效')
        data = self.render(case,kind+('_dxf' if format=='dxf' else ''),circuit=circuit,section=section)
        return dict(name=f'{kind}.{format}', content=b64encode(data).decode('ascii'))

    def export_report(self, case):
        return dict(name='计算报告.docx',content=b64encode(self.render(case,'report')).decode('ascii'))

    def request(self, request):
        if not isinstance(request,dict):
            raise ValueError('请求必须为 JSON 对象')
        args = request.copy()
        action = args.pop('action',None)
        if action not in ('get_version','get_models','validate_case','calculate','get_drawings',
                          'export_drawing','export_report','migrate_case'):
            raise ValueError('未知模块操作')
        return getattr(self,action)(**args)
