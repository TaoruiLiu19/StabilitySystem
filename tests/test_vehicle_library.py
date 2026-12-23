from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import unittest
from tempfile import TemporaryDirectory
from app.library import Library
from app.vehicle_reference_seed import REFERENCE_TRAILERS


class VehicleLibraryTests(unittest.TestCase):
    def test_vehicle_data_and_curves_are_scoped(self):
        with TemporaryDirectory() as path:
            library = Library(path)
            model = dict(n=6,a_m=1.5,m2_t=20,yg_mm=9,xg_mm=10,m1_t=200,
                         tan_alpha_pct=4,route_sections=[{'name':'x'}],
                         tyre_curve='0:0,10:1',hydraulic_pressure_curve='0:0,50:10',
                         accumulator_pv_curve=[[3,1],[10,.3]])
            key = library.add('vehicle','实车',model)
            row = library.read(key)
            self.assertEqual(row['vehicle_source'],'personal')
            self.assertEqual(set(row['model']),{'n','a_m','m2_t','tyre_curve','hydraulic_pressure_curve','accumulator_pv_curve'})
            self.assertEqual(row['model']['accumulator_pv_curve'],'3.0:1.0,10.0:0.3')
            for curve in ('tyre_curve','hydraulic_pressure_curve','accumulator_pv_curve'):
                with self.assertRaises(ValueError):
                    library.add('vehicle','无效',{**model,curve:'1:1,1:2'})
            entries = library.list()['records']
            self.assertEqual([e['id'] for e in entries if e['vehicle_source']=='personal'],[key])

    def test_twin_configuration_does_not_copy_current_loading(self):
        with TemporaryDirectory() as path:
            library = Library(path)
            vehicle = dict(n=6,a_m=1.5,m2_t=20,column_count='4纵列',circuit_count='6回路',
                           twin_trailer_enabled=True,twin_left_track_m=2.4,twin_clear_gap_m=.6,
                           twin_right_track_m=2.4,twin_coupling_vertical_kN_mm=20,
                           twin_deck_height_mm=-15,twin_load_share_left=.6,twin_traction_force_kN=120,
                           hydraulic_interconnects=[['A','D']])
            record = library.read(library.add('vehicle','横向车组',vehicle))['model']
            self.assertTrue(record['twin_trailer_enabled'])
            self.assertEqual(record['twin_deck_height_mm'],-15)
            self.assertEqual(record['hydraulic_interconnects'],'A-D')
            self.assertNotIn('twin_load_share_left',record)
            self.assertNotIn('twin_traction_force_kN',record)
            with self.assertRaises(ValueError):
                library.add('vehicle','未定义净距',{**vehicle,'twin_clear_gap_m':0})

    def test_initialized_listing_does_not_request_a_write_lock(self):
        with TemporaryDirectory() as path:
            library = Library(path)
            key = library.add('project', '工程', dict(case_name='大工程', notes='x' * 50000))
            before = library.list()
            with closing(library._connect()) as writer:
                writer.execute('BEGIN IMMEDIATE')
                self.assertEqual(Library(path).list(), before)
                writer.rollback()
            project = next(row for row in before['records'] if row['id']==key)
            self.assertNotIn('payload', project)
            self.assertEqual(len(library.read(key)['model']['notes']), 50000)

    def test_clean_seed_is_inserted_once_and_respects_removal(self):
        with TemporaryDirectory() as path:
            library = Library(path)
            with ThreadPoolExecutor(max_workers=2) as pool:
                first, second = pool.map(lambda _: Library(path).list()['records'], range(2))
            self.assertEqual(len(first), 7)
            self.assertEqual(first, second)
            self.assertTrue(all(row['vehicle_source']=='legacy_reference' for row in first))
            names = set()
            for entry in first:
                data = library.read(entry['id'])['model']
                names.add(data['vehicle_name'])
                self.assertEqual(
                    set(data), {'vehicle_name','column_count','a_m','b_m','d_m','H0_m','q_tyre','case_vehicle_source'})
                self.assertGreater(data['a_m'], 0)
                self.assertIn('n', entry['missing_vehicle_keys'])
                self.assertIn('m2_t', entry['missing_vehicle_keys'])
                self.assertIn('H2_m', entry['missing_vehicle_keys'])
            self.assertEqual(names, {vehicle.vehicle_name for vehicle in REFERENCE_TRAILERS})
            dropped = first[0]
            library.remove(dropped['id'])
            remaining = Library(path).list()['records']
            self.assertEqual(remaining, first[1:])
            for entry in remaining:
                library.remove(entry['id'])
            self.assertEqual(Library(path).list()['records'], [])

    def test_existing_import_is_preserved_and_personal_name_cannot_replace_seed(self):
        with TemporaryDirectory() as path:
            library = Library(path)
            matched, same_personal_name = REFERENCE_TRAILERS[:2]
            personal = library.add('vehicle', same_personal_name.vehicle_name,
                                   dict(n=8,a_m=1.6,m2_t=50,vehicle_name=same_personal_name.vehicle_name))
            with closing(library._connect()) as db, db:
                db.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?,?)',
                           ('already-here','vehicle',matched.vehicle_name+'｜旧库参考','旧库参考','today',0,
                            'DajianData.Guache',json.dumps(dict(vehicle_name=matched.vehicle_name,a_m=8.3))))
            rows = library.list()['records']
            references = [e for e in rows if e['vehicle_source']=='legacy_reference']
            self.assertEqual(len(references), 7)
            self.assertEqual([e['id'] for e in references if e['title'].startswith(matched.vehicle_name)],
                             ['already-here'])
            self.assertEqual(library.read('already-here')['model']['a_m'],8.3)
            self.assertEqual(library.read(personal)['model']['m2_t'],50)
            self.assertEqual(sum(e['title'].startswith(same_personal_name.vehicle_name) for e in rows),2)
            library.remove('already-here')
            self.assertEqual(len(Library(path).list()['records']), 7)

    def test_legacy_row_does_not_need_schema_change(self):
        with TemporaryDirectory() as path:
            library = Library(path)
            with closing(library._connect()) as db, db:
                db.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?,?)',(
                    'a','vehicle','型号｜旧库参考','旧库参考','today',0,'DajianData.Guache',
                    json.dumps(dict(a_m=1.5,d_m=1.2,n=5,m2_t=25))))
            row = next(e for e in library.list()['records'] if e['id']=='a')
            self.assertEqual(row['vehicle_source'],'legacy_reference')
            self.assertEqual(row['filled_vehicle_keys'],['a_m','d_m'])
            self.assertIn('n', row['missing_vehicle_keys'])
            self.assertNotIn('n', library.read('a')['model'])
            self.assertNotIn('m2_t', library.read('a')['model'])
