import unittest

from benchmark.outcomes import outcomes


def row(key, case='late', **overrides):
    return dict(dict(id=key, supported=True, match=case, quality={'rule':True,'test':True}), **overrides)


class Outcomes(unittest.TestCase):
    def compare(self, x, y):
        return outcomes(['late','missing','other'], {'x':x, 'y':y}, ['rule','test'])

    def test_never_pool_quality_across_duplicates_or_runs(self):
        x = [row('1',quality={'rule':False,'test':True}),row('2',quality={'rule':True,'test':False}),
             row('3','other')]
        y = [row('1'),row('2'),row('3',None)]
        out = self.compare(x,y)
        self.assertEqual(out['detected']['counts'],{'x':2,'y':1})
        self.assertEqual(out['detected']['stableRecall'],1/3)
        self.assertEqual(out['accepted']['every'],[])
        self.assertEqual(out['accepted']['counts'],{'x':1,'y':1})
        self.assertEqual(out['runs']['x']['lost'],{'late':{'1':['rule'],'2':['test']}})
        self.assertEqual(out['runs']['y']['missed'],['missing','other'])
        self.assertEqual(out['runs']['y']['supported'],3)

    def test_disagreement_is_visible_and_cannot_earn_credit(self):
        x=[row('a',recheck=None),row('b',recheck='other'),row('c',None,recheck='missing')]
        out=self.compare(x,[row('a')])
        self.assertEqual(len(out['runs']['x']['disagreements']),3)
        self.assertEqual(out['detected']['counts']['x'],0)
        self.assertFalse(out['accepted']['every'])
        self.assertEqual(self.compare([row('d',recheck='late')],[row('e')])['accepted']['every'],['late'])

    def test_empty_and_invalid(self):
        self.assertIsNone(outcomes([],{'x':[], 'y':[]},['rule'])['detected']['stableRecall'])
        self.assertEqual(self.compare([],[])['detected']['stableRecall'],0)
        for x in ([row('a'),row('a')], [row('a',supported=False)], [row('a','no')],
                  [row('a',recheck='no')], [row('a',quality={'test':True})],
                  [row('a',quality={'test':1,'rule':False})]):
            with self.assertRaises(ValueError):
                self.compare(x,[])
