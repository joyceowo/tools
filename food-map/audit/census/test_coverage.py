import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from census.coverage import summarize


class CoverageTests(unittest.TestCase):
    def event(self, key, category, complete=False):
        return dict(id=key,kind='grid_category',grid_id='g1',category=category,
                    checked_at='2026-11-30',query='grid restaurant',source_urls=['https://www.google.com/maps'],
                    complete=complete,all_results_reviewed=complete,result_limit_resolved=complete,root_reviewed=complete)

    def test_counts_are_derived_from_real_complete_categories(self):
        result=summarize([self.event('one','麵店',True)],['g1'],['麵店','飲料'])
        self.assertEqual(len(result['completed']),1)
        self.assertFalse(result['full_grids'])
        result=summarize([self.event('one','麵店',True),self.event('two','飲料',True)],['g1'],['麵店','飲料'])
        self.assertEqual(result['full_grids'],{'g1'})

    def test_partial_area_query_never_completes_a_grid(self):
        e=self.event('area','麵店');e['kind']='area_search'
        result=summarize([e],['g1'],['麵店'])
        self.assertEqual(result['area_search_events'],1)
        self.assertFalse(result['completed'])
        e['complete']=True
        with self.assertRaises(ValueError):summarize([e],['g1'],['麵店'])

    def test_incomplete_limit_proof_and_duplicate_events_are_rejected(self):
        e=self.event('bad','麵店',True);e['result_limit_resolved']=False
        with self.assertRaises(ValueError):summarize([e],['g1'],['麵店'])
        e=self.event('same','麵店')
        with self.assertRaises(ValueError):summarize([e,e],['g1'],['麵店'])

if __name__=='__main__':
    unittest.main()
