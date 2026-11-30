import unittest
from review_registry import identity_key, previous_review, skip_known_unqualified


class ReviewRegistryTests(unittest.TestCase):
    def setUp(self):
        self.seed = dict(id='original',name='測試店',branch='新店',address='新店區北新路1號',urls=['https://official.example'])
        self.old = dict(id='original',qualification_status='confirmed_unqualified',reviewed=True,negative_confirmation={'basis':'owner_statement','evidence':'店家明示僅受理平台','sources':['https://official.example/notice'],'checked_at':'2026-11-30'},
                        known_urls=['https://official.example'],identity_keys=[identity_key('測試店','新店','新店區北新路1號')])
        self.registry = {'records':[self.old]}

    def test_same_id_or_unambiguous_name_branch_address_reuses_decision(self):
        self.assertTrue(skip_known_unqualified(self.seed,self.registry))
        other = dict(self.seed,id='new-source',name='測 試 店',address='231新店區北新路1號')
        self.assertTrue(skip_known_unqualified(other,self.registry))
        self.assertFalse(skip_known_unqualified(dict(other,address='新店區北新路2號'),self.registry))
        self.assertFalse(skip_known_unqualified(dict(other,name='新店家'),self.registry))
        self.assertIsNone(previous_review(other,{'records':[self.old,dict(self.old,id='ambiguous')]}))

    def test_new_links_initial_review_or_changed_decision_are_never_suppressed(self):
        self.assertFalse(skip_known_unqualified(dict(self.seed,urls=['https://official.example/new-order']),self.registry))
        self.assertFalse(skip_known_unqualified(self.seed,self.registry,['https://official.example/new-order']))
        for change in ({'qualification_status':'pending'},{'qualification_status':'not_qualified'},{'qualification_status':'qualified'},{'negative_confirmation':{}}):
            self.assertFalse(skip_known_unqualified(self.seed,{'records':[dict(self.old,**change)]}))

if __name__=='__main__':
    unittest.main()
