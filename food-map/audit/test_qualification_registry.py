import json
import tempfile
import unittest
from pathlib import Path
from qualification_registry import reconcile, set_decision


def proposal(key='shop', state='pending', urls=None):
    return dict(id=key,name='店家',branch='',address='北新路1號',qualification_status=state,
                reason='待核入口' if state=='pending' else '直接入口已核',checked_at='2026-11-30',
                sources=['https://official.example'],known_urls=urls or ['https://official.example'],
                workflow={'completed_steps':[], 'next_step':'核店家回覆'})


class RegistryTests(unittest.TestCase):
    def test_migration_reclassifies_unknown_absence_and_retains_history(self):
        previous={'schema_version':1,'records':[dict(proposal(),qualification_status='not_qualified')]}
        result=reconcile(previous,[proposal()])[0]
        self.assertEqual(result['qualification_status'],'pending')
        self.assertEqual(result['decision_history'][0]['from_status'],'not_qualified')
        self.assertEqual(result['recheck_policy'],'resume_unfinished_steps')

    def test_rebuild_is_idempotent_and_does_not_delete_unimported_ids(self):
        records=reconcile({},[proposal(),proposal('other')])
        previous={'schema_version':2,'records':records}
        self.assertEqual(reconcile(previous,[proposal(),proposal('other')]),records)
        self.assertEqual({r['id'] for r in reconcile(previous,[proposal()])},{'shop','other'})

    def test_manual_decisions_survive_source_rebuild_and_new_urls_reopen_negative(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'registry.json'
            path.write_text(json.dumps({'schema_version':2,'records':reconcile({},[proposal()])}),'utf-8')
            with self.assertRaises(ValueError):
                set_decision(path,'shop','confirmed_unqualified','搜尋沒有結果','2026-11-30',['https://official.example'])
            set_decision(path,'shop','confirmed_unqualified','店家聲明不受理直接訂餐','2026-11-30',['https://official.example/notice'],'owner_statement')
            saved=json.loads(path.read_text('utf-8'))
            result=reconcile(saved,[proposal(state='qualified')])[0]
            self.assertEqual(result['qualification_status'],'confirmed_unqualified')
            reopened=reconcile(saved,[proposal(urls=['https://official.example/new-order'])])[0]
            self.assertEqual(reopened['qualification_status'],'pending')
            self.assertEqual(reopened['decision_history'][-1]['basis'],'new_entrance_evidence')

    def test_direct_manual_status_edit_is_not_overwritten(self):
        records=reconcile({},[proposal(state='qualified')])
        records[0]['qualification_status']='pending'
        records[0]['reason']='人工要求補核分店'
        result=reconcile({'schema_version':2,'records':records},[proposal(state='qualified')])[0]
        self.assertEqual(result['qualification_status'],'pending')
        self.assertEqual(result['reason'],'人工要求補核分店')

    def test_duplicate_ids_and_unproven_negative_fail_closed(self):
        with self.assertRaises(ValueError):
            reconcile({},[proposal(),proposal()])
        old=proposal(state='confirmed_unqualified')
        with self.assertRaises(ValueError):
            reconcile({'schema_version':2,'records':[old]},[proposal()])

if __name__=='__main__':
    unittest.main()
