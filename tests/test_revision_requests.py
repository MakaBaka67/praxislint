"""Verified effects with weak wording stay out of the ready backlog."""
import unittest
import audit
import backlog
import evidence_requests
from test_clarification import custom


def graded(**overrides):
    quality=dict(supported=True,minimal=True,priority=True,testable=True,rule=True)
    quality.update(overrides)
    return dict(decision='confirmed' if all(quality.values()) else 'disputed',source='reader:8',
                counterexample='one field works',quality=quality)


def check(key='F1.1',**changes):
    return dict(custom(**changes),scope='operation',target='read',paths=['E1'],challenge=True,
                profile={'entries':[dict(key='E1',operation='command read',label='read')]},key=key)


class RevisionRequests(unittest.TestCase):
    def test_project_mismatch_is_a_review_request_not_a_new_defect(self):
        row=check()
        audit.project([row],{'F1.1':graded(rule=False,testable=False)})
        self.assertEqual(row['revisionNeeds'],['rule','testable'])
        self.assertEqual(row['decision'],'disputed')
        self.assertEqual(row['status'],'UNKNOWN')
        self.assertNotIn('fix',row)
        self.assertNotIn('priority',row)
        data=backlog.build(dict(checks=[row],revision='v1',digest='a'*64),dict(id='demo'))
        self.assertFalse(data['items'])
        request,=evidence_requests.build(data)['requests']
        self.assertEqual(request['recipient'],'agent')
        self.assertEqual(request['evidence'],'revision')
        self.assertEqual(request['questions'][0]['basis'],row['basis'])
        self.assertIn(row['nextCheck'],backlog.html(data))
        for name in ('key','counterexample','challenge','verification'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                evidence_requests.build(dict(data,questions=[{k:v for k,v in row.items() if k!=name}]))
        for bad in (dict(row,decision='confirmed'),dict(row,revisionNeeds=['rule']),
                    dict(row,challenge=False),dict(row,status='PARTIAL'),
                    dict(row,quality=dict(row['quality'],supported=False)),dict(row,heldBy='F1.2')):
            with self.assertRaises(ValueError):
                evidence_requests.build(dict(data,questions=[bad]))

    def test_without_supported_effect_no_editorial_repair(self):
        for verdict in (graded(supported=False,rule=False),dict(decision='unknown',source='missing')):
            row=check()
            audit.project([row],{'F1.1':verdict})
            self.assertNotIn('revisionNeeds',row)
            self.assertNotIn('fix',row)
            self.assertEqual(row['nextCheck'],verdict['source'])

    def test_independent_decisions_for_same_text(self):
        one,two,three=check(),check('F2.1'),check('F3.1')
        audit.project([one,two,three],{'F1.1':graded(priority=False),'F2.1':graded(minimal=False),
                                     'F3.1':graded()})
        self.assertEqual(one['revisionNeeds'],['priority'])
        self.assertEqual(two['revisionNeeds'],['minimal'])
        self.assertNotIn('revisionNeeds',three)
        self.assertEqual(three['status'],'UNKNOWN')
        self.assertTrue(three['heldBy'])
