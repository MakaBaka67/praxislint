"""Resolve a proposed grouping without converting uncertainty into a task."""
from copy import deepcopy
import unittest

import backlog
from test_backlog import decision, report, project
from test_backlog_p4 import run, reviewed, custom


def open_check(**kwargs):
    row=reviewed()
    base={k:row[k] for k in ('id','scope','target','paths')}
    return dict(dict(base,category='question',status='UNKNOWN',source='notes.md:5',
                     nextCheck='confirm retry condition'),**kwargs)


def confirmed(group):
    a,*rest=[m['key'] for m in group['members']]
    return {'into':a,'from':rest,'reason':'single publication guard',
            'confirmation':dict(token=group['mergeToken'],reviewer='editor-b',independent=True,
                                source='queue.py:42',counterexample='separate preview store')}


class Handoff(unittest.TestCase):
    def test_exact_participants_even_when_a_question_matches_twice(self):
        a=reviewed()
        b=custom()
        extra=reviewed(id='API-004',fix='guard the independent preview',rootCause=dict(boundary='other',mechanism='different'))
        q=open_check(rootCause=a['rootCause'])
        data=run('x',None,a,b,extra,open_check(target='unrelated'),q)
        groups={g['kind']:g for g in data['handoffReviews']}
        self.assertEqual(set(groups),{'check','root'})
        for g in groups.values():
            self.assertEqual(g['questions'],[1])
            self.assertNotIn('mergeToken',g)
            self.assertTrue(g['nextCheck'])
            for member in g['members']:
                self.assertEqual(member['evidence'],[0])
        self.assertEqual(len(groups['root']['members']),2)
        self.assertEqual(len(groups['check']['members']),1)
        for item in data['items']:
            refs={g['ref'] for g in groups.values() if item['key'] in {m['key'] for m in g['members']}}
            self.assertEqual(set(item['reviewRefs']),refs)
            self.assertEqual(item['readyForHandoff'],not refs)
        for fn in [backlog.brief,backlog.markdown,backlog.html]:
            text=fn(data)
            for g in groups.values():
                self.assertIn(g['ref'],text)
            self.assertIn('questions[1]',text)

    def test_reviewed_merge_binds_scope_without_losing_acceptance(self):
        a,b=reviewed(),custom(acceptance='one write')
        raw=run('x',None,a,b)
        group,=raw['handoffReviews']
        merge=confirmed(group)
        new=run('x',raw,b,a,merges=[merge])
        item,=new['items']
        self.assertTrue(item['readyForHandoff'])
        self.assertEqual(len(item['evidence']),2)
        self.assertFalse(new['handoffReviews'])
        for fn in [backlog.brief,backlog.markdown,backlog.html]:
            self.assertIn('editor-b',fn(new))
        for fn in [backlog.markdown,backlog.html]:
            for s in ('one write','one event','queue.py:42','separate preview store'):
                self.assertIn(s,fn(new))
        for change in [dict(token='x'*64),dict(independent=1),dict(independent=False),
                       dict(reviewer=' '),dict(source=''),dict(counterexample='')]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                run('x',raw,a,b,merges=[dict(merge,confirmation=dict(merge['confirmation'],**change))])
        for rows in [(a,), (a,dict(b,fix='alternative')), (a,dict(b,source='other:2')),
                     (a,b,open_check()),(a,b,reviewed(id='API-003'))]:
            with self.subTest(rows=len(rows)),self.assertRaises(ValueError):
                run('x',None,*rows,merges=[merge])
        with self.assertRaises(ValueError):
            run('y',raw,a,b,merges=[merge])
        with self.assertRaises(ValueError):
            backlog.build(dict(report(a,b),revision='x',digest='changed'),project(merges=[merge]))
        with self.assertRaises(ValueError):
            run('x',None,a,b,merges=[dict(merge,review='unclear')])
        self.assertFalse(run('x',None,a,b,open_check())['items'][0]['readyForHandoff'])

    def test_check_link_is_scoped_to_one_member_of_manual_merge(self):
        a,b=reviewed(),custom()
        rows=run('x',None,a,b)['items']
        first,second=sorted(rows,key=lambda x:x['evidence'][0]['id'])
        merge={'into':first['key'],'from':[second['key']],'reason':'same worker'}
        q=open_check(id=b['id'],target=b['target'],basis=b['basis'])
        data=run('x',None,a,b,q,merges=[merge])
        group,=data['handoffReviews']
        self.assertEqual(group['members'],[dict(key=first['key'],evidence=[1])])
        self.assertFalse(data['items'][0]['readyForHandoff'])
        self.assertNotIn('mergeToken',group)

    def test_question_identity_change_preserves_owner_and_ignores_order(self):
        a=reviewed()
        q=open_check()
        other=open_check(id='API-004')
        owner=decision(run('x',None,a)['items'][0],status='accepted')
        baseline=run('x',None,a,q,other,decisions=[owner])
        swapped=run('y',baseline,a,other,q,decisions=[owner])
        self.assertEqual(swapped['items'][0]['change'],'unchanged')
        self.assertEqual(swapped['handoffReviews'][0]['questions'],[1])
        changed=run('z',swapped,a,dict(q,nextCheck='new question'),decisions=[owner])
        self.assertEqual(changed['items'][0]['change'],'changed')
        self.assertEqual(changed['items'][0]['decision'],owner)
        self.assertFalse(changed['items'][0]['readyForHandoff'])
        old=deepcopy(baseline)
        del old['handoffReviews']
        del old['items'][0]['reviewRefs']
        self.assertFalse(run('x',old,a,q)['items'][0]['readyForHandoff'])
        for renderer in (backlog.html,backlog.markdown,backlog.brief):
            self.assertTrue(renderer(old))

    def test_confirmation_cannot_reuse_hidden_token_during_owner_review(self):
        a,b=reviewed(),custom()
        raw=run('x',None,a,b)
        merge=confirmed(raw['handoffReviews'][0])
        item=next(i for i in raw['items'] if i['key']==merge['into'])
        config=dict(decisions=[decision(item,status='accepted')],signals=['capacity'])
        self.assertNotIn('mergeToken',run('x',None,a,b,**config)['handoffReviews'][0])
        with self.assertRaises(ValueError):
            run('x',None,a,b,merges=[merge],**config)

    def test_split_merge_cannot_reactivate_a_stale_decision(self):
        a,b=reviewed(),custom()
        raw=run('x',None,a,b)
        merge=confirmed(raw['handoffReviews'][0])
        name=merge['from'][0]
        owner=decision(next(i for i in raw['items'] if i['key']==name),status='accepted')
        first=run('x',None,a,b,decisions=[owner])
        for m in (merge,{k:v for k,v in merge.items() if k!='confirmation'}):
            merged=run('x',first,a,b,merges=[m])
            again=run('x',merged,a,b,merges=[m])
            for previous in (again,run('y',again),run('y',again,a)):
                split=run('z',previous,dict(a,fix='new A'),dict(b,fix='new B'))
                self.assertFalse(any(i['decision'] for i in split['items']))
                new=run('w',split,dict(a,fix='new A'),dict(b,fix='new B'),decisions=[owner])
                restored,=[i for i in new['items'] if i['key']==name]
                self.assertEqual(restored['lane'],'review')
                self.assertEqual(restored['decisionContent'],'unmatched')

    def test_locations_do_not_change_review_identity_but_invalidate_confirmation(self):
        a,b=reviewed(),custom()
        raw=run('x',None,a,b)
        moved=run('x',raw,dict(a,key='F9.1',source='worker.py:89'),b)
        self.assertTrue(all(i['change']=='unchanged' for i in moved['items']))
        self.assertNotEqual(raw['handoffReviews'][0]['mergeToken'],moved['handoffReviews'][0]['mergeToken'])
        old=deepcopy(raw)
        del old['handoffReviews']
        for i in old['items']: del i['reviewRefs']
        self.assertTrue(all(i['change']=='unchanged' for i in run('x',old,a,b)['items']))

    def test_multiple_sources_and_large_shared_group_are_indexed_once(self):
        rows=[reviewed(id=f'API-{n:03d}') for n in range(300)]
        data=run('x',None,*rows,dict(rows[0],source='second.py:2'))
        group,=data['handoffReviews']
        self.assertEqual(len(group['members']),300)
        self.assertEqual(sum(len(m['evidence']) for m in group['members']),301)
        self.assertTrue(all(i['reviewRefs']==[group['ref']] for i in data['items']))
        self.assertIn('evidence[1]',backlog.markdown(data))
        proof=confirmed(group)
        proof['from'].pop()
        with self.assertRaises(ValueError):
            run('x',None,*rows,dict(rows[0],source='second.py:2'),merges=[proof])

    def test_linked_question_is_escaped_and_change_of_promise_is_visible(self):
        a=custom()
        q=open_check(id=a['id'],target=a['target'],basis=a['basis'],nextCheck='<unsafe>')
        first=run('x',None,a,q)
        self.assertIn('&lt;unsafe&gt;',backlog.html(first))
        self.assertNotIn('<unsafe>',backlog.html(first))
        changed=run('y',first,a,dict(q,basis=dict(q['basis'],promise='other guarantee')))
        self.assertEqual(changed['items'][0]['change'],'changed')

    def test_repeated_confirmation_uses_the_merged_decision_scope(self):
        a,b=reviewed(),custom()
        raw=run('x',None,a,b)
        merge=confirmed(raw['handoffReviews'][0])
        combined=run('x',raw,a,b,merges=[merge])['items'][0]
        config=dict(merges=[merge],decisions=[decision(combined,status='accepted')])
        first=run('x',raw,a,b,**config)
        again=run('x',first,a,b,**config)
        self.assertEqual(again['items'][0]['lane'],'accepted')
        self.assertEqual(again['items'][0]['change'],'unchanged')
        with self.assertRaises(ValueError):
            run('x',again,a,b,signals=['capacity'],**config)

    def test_gap_then_partial_return_preserves_all_missing_criteria(self):
        a,b=reviewed(),custom()
        raw=run('x',None,a,b)
        merge=confirmed(raw['handoffReviews'][0])
        merged=run('x',raw,a,b,merges=[merge])
        absent=run('y',run('y',merged))
        for missing,present in ((a,b),(b,a)):
            orig,=run('x',None,missing)['items']
            data=run('z',absent,present)
            self.assertEqual([v['key'] for v in data['comparison']['notObserved']],[orig['key']])
            m,=data['history']['absent']
            self.assertEqual(m['criteria'],[[orig['key'],missing['acceptance']]])
            self.assertEqual(m['content'],orig['content'])
            self.assertFalse(data['comparison']['fixed'])

    def test_pending_fix_survives_temporary_merge_in_either_direction(self):
        from test_backlog_p4 import check
        a,b=reviewed(),custom(acceptance='one event')
        raw=run('x',None,a,b)
        merge=confirmed(raw['handoffReviews'][0])
        for single in (a,b):
            original=run('v1',None,single)
            fixed=run('v3',original,rechecks=[check(original['items'][0])])
            pending=run('v4',fixed,single,open_check(rootCause=a['rootCause']))
            merged=run('x',pending,a,b,merges=[merge])
            repeated=run('x',merged,a,b,merges=[merge])
            restored=run('z',repeated,single)
            self.assertEqual(restored['items'][0]['change'],'returned')
            self.assertEqual(restored['comparison']['returned'][0]['fixedAt'],'v3')
            self.assertFalse(run('w',restored,single)['comparison']['returned'])

    def test_new_token_for_same_review_is_not_a_new_task(self):
        a,b=reviewed(),custom()
        first=run('x',None,a,b)
        config=confirmed(first['handoffReviews'][0])
        merged=run('x',first,a,b,merges=[config])
        next_config=confirmed(run('y',merged,a,b)['handoffReviews'][0])
        self.assertNotEqual(config,next_config)
        again=run('y',merged,a,b,merges=[next_config])
        self.assertEqual(again['items'][0]['change'],'unchanged')
        next_config['confirmation']['counterexample']='separate preview is on a different queue'
        self.assertEqual(run('y',again,a,b,merges=[next_config])['items'][0]['change'],'changed')

    def test_partial_return_from_legacy_gap_requires_rebuild(self):
        a,b=reviewed(),custom()
        merge=confirmed(run('x',None,a,b)['handoffReviews'][0])
        gap=run('y',run('x',None,a,b,merges=[merge]))
        del gap['history']['absent'][0]['members']
        with self.assertRaisesRegex(ValueError,'Rebuild'):
            run('z',gap,a)

    def test_pending_return_identifies_the_exact_group_not_just_anchor(self):
        from test_backlog_p4 import check
        a,b,c=custom(acceptance='one event'),reviewed(),reviewed(id='API-002')
        name=run('x',None,a)['items'][0]['key']
        def combine(rev,before,other):
            preview=run(rev,before,a,other)
            merge=confirmed(preview['handoffReviews'][0])
            if merge['into']!=name:
                merge['into'],merge['from'][0]=merge['from'][0],merge['into']
            return run(rev,before,a,other,merges=[merge])
        first=combine('v1',None,b)
        proof=check(first['items'][0],'v2')
        proof['checks'].append(dict(proof['checks'][0],backlogKey=first['items'][0]['merge']['from'][0]))
        fixed=run('v2',first,rechecks=[proof])
        other=combine('v3',fixed,c)
        again=combine('v4',other,b)
        self.assertEqual(again['comparison']['returned'][0]['fixedAt'],'v2')
        self.assertNotIn('mergedReturns',again['history'])

    def test_pending_return_never_supersedes_later_acceptance_or_owner_decision(self):
        from test_backlog_p4 import check
        a,b=custom(),reviewed()
        initial=run('x',None,a)['items'][0]
        name=initial['key']
        original=run('v1',None,a,decisions=[decision(initial)])
        fixed=run('v2',original,rechecks=[check(original['items'][0],'v2')])
        merge=confirmed(run('x',None,a,b)['handoffReviews'][0])
        if merge['into']!=name:
            merge['into'],merge['from'][0]=merge['from'][0],merge['into']
        merged=run('x',fixed,a,b,merges=[merge])
        owner=decision(merged['items'][0],status='accepted')
        newer=run('x',merged,a,b,merges=[merge],decisions=[owner])
        self.assertEqual(newer['items'][0]['lane'],'accepted')
        for previous in (newer,run('v4',run('v3',newer))):
            separate=run('v5',previous,a)
            self.assertEqual(run('v6',separate,a,decisions=[owner])['items'][0]['lane'],'review')
        for order in (merge,dict(merge,into=merge['from'][0],**{'from':[name]})):
            pair=run('x',fixed,a,b,merges=[order])
            partial=run('v4',pair,b)
            later=run('v5',partial,rechecks=[check(original['items'][0],'v5')])
            self.assertEqual(run('v6',later,a)['comparison']['returned'][0]['fixedAt'],'v5')

    def test_rechecking_known_revision_does_not_consume_a_future_return(self):
        from test_backlog_p4 import check
        a=reviewed()
        initial=run('v1',None,a)
        fixed=run('v2',initial,rechecks=[check(initial['items'][0],'v2')])
        for revision in ('v1','v2'):
            repeated=run(revision,fixed,a)
            self.assertFalse(repeated['comparison']['returned'])
            later=run('v3',repeated,a)
            self.assertEqual(later['comparison']['returned'][0]['fixedAt'],'v2')
            self.assertFalse(run('v4',later,a)['comparison']['returned'])

    def test_review_pending_for_merged_return_retains_each_missing_member(self):
        from test_backlog_p4 import check
        a,b=reviewed(),custom(acceptance='one event')
        orig=run('v1',None,a,b)
        merge=confirmed(orig['handoffReviews'][0])
        del merge['confirmation']
        first=run('v1',orig,a,b,merges=[merge])
        proof=check(first['items'][0],'v2')
        proof['checks'].append(dict(proof['checks'][0],backlogKey=merge['from'][0]))
        fixed=run('v2',first,rechecks=[proof])
        pending=run('v3',fixed,a,b,open_check(),merges=[merge])
        self.assertIn('pendingReturn',pending['items'][0])
        for prior in (pending,run('v4',pending)):
            for present,missing in [(a,b),(b,a)]:
                single,=run('v1',None,missing)['items']
                partial=run('v5',prior,present)
                self.assertIn(single['key'],[i['key'] for i in partial['comparison']['notObserved']])
                verified=run('v6',partial,rechecks=[check(single,'v6')])
                self.assertEqual(verified['comparison']['fixed'][0]['key'],single['key'])

class AddressReview(unittest.TestCase):
    def test_source_issue_withholds_merge_and_invalidates_prior_confirmation(self):
        checks = (reviewed(key='F2.1'), custom(key='F2.2'))
        doc = report(*checks)
        original = backlog.build(doc, project())
        group, = original['handoffReviews']
        merge = confirmed(group)
        issue = dict(flow='print', field='check/F2.1', index=1, key='print/location/check/F2.1/1',
                     reason='outside', limit=6, end=22)
        doc['flowSources'] = dict(total=7, open=[issue])
        doc['scenarioCoverage'] = dict(flows=[dict(id='print', name='Print', paths=['E2'])],
                                       results=[dict(refs=['F2.1'], sourceIssues=[issue['key']])])
        held = backlog.build(doc, project())
        root, = [row for row in held['handoffReviews'] if row['kind']=='root']
        self.assertEqual(root['questions'], [0])
        self.assertNotIn('mergeToken', root)
        self.assertFalse(any(row['readyForHandoff'] for row in held['items']))
        with self.assertRaisesRegex(ValueError, 'Stale or incomplete'):
            backlog.build(doc, project(merges=[merge]))

    def test_open_source_on_pass_prevents_accepting_a_fix(self):
        from test_backlog_p4 import check
        before = run('v1', None, reviewed())
        proof = check(before['items'][0])
        passed = dict(id='DEV-001', target='worker', scope='operation', key='F2.1',
                      category='observation', paths=['E2'], source='demo.py:8', status='PASS')
        data = dict(report(passed), revision='v3')
        self.assertTrue(backlog.build(data, project(rechecks=[proof]), before)['comparison']['fixed'])
        issue = dict(flow='print', field='stage/1', index=1, key='print/location/stage/1/1',
                     reason='unindexed')
        data['flowSources'] = dict(total=7, open=[issue])
        data['scenarioCoverage'] = dict(flows=[dict(id='print', name='Print', paths=['E2'])],
                                        results=[dict(refs=['F2.1'], sourceIssues=[issue['key']])])
        with self.assertRaisesRegex(ValueError, 'unresolved check'):
            backlog.build(data, project(rechecks=[proof]), before)
        self.assertTrue(backlog.build(data, project(), before)['comparison']['notObserved'])
        passed['target'] = 'other'
        self.assertTrue(backlog.build(data, project(rechecks=[proof]), before)['comparison']['fixed'])

    def test_location_review_is_specific_to_the_affected_aspect(self):
        first = reviewed(key='F1.1', aspect='first')
        del first['rootCause']
        second = dict(first, key='F1.2', aspect='second', cause='separate')
        data = report(first, second)
        issue = dict(flow='print', field='check/F1.1', index=1, key='print/location/check/F1.1/1',
                     reason='format')
        data['flowSources'] = dict(total=7, open=[issue])
        data['scenarioCoverage'] = dict(flows=[dict(id='print', name='Print', paths=['E2'])],
                                        results=[dict(refs=['F1.1'], sourceIssues=[issue['key']])])
        board = backlog.build(data, project())
        self.assertEqual(len(board['items']), 2)
        location, = [r for r in board['handoffReviews'] if r['kind'] == 'location']
        work, = [r for r in board['handoffReviews'] if r['kind'] == 'work']
        self.assertNotIn('mergeToken', work)
        for item in board['items']:
            self.assertIn(work['ref'], item['reviewRefs'])
            self.assertEqual(location['ref'] in item['reviewRefs'], item['evidence'][0]['key'] == 'F1.1')
            self.assertFalse(item['readyForHandoff'])
        # The issue remains specific to that aspect when the edits differ.
        second['fix'] = 'guard the preview'
        board = backlog.build(data, project())
        for item in board['items']:
            held = item['evidence'][0]['key'] == 'F1.1'
            self.assertEqual(bool(item['reviewRefs']), held)
            self.assertEqual(item['readyForHandoff'], not held)
