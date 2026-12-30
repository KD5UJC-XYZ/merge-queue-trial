"""Which pull request may enter main: only one from promote/<sha>, an unchanged snapshot of dev."""
import json, os, re, subprocess, sys
E = os.environ
def sh(*a): return subprocess.run(a, check=True, capture_output=True, text=True).stdout.strip()
def need(ok, why):
    if not ok: sys.exit('REFUSED: ' + why)
def promotion(ref, sha, repo):
    need(repo == E['REPO'], 'a promotion comes from this repository')
    need(re.fullmatch(r'promote/[0-9a-f]{40}', ref) and ref == 'promote/' + sha, f'{ref} is not promote/<its own commit>')
    sh('git', 'fetch', '-q', 'origin', '+refs/heads/dev:refs/remotes/origin/dev', sha)
    need(sha in sh('git', 'rev-list', '--first-parent', 'origin/dev').split(), 'the commit is not on dev')
print('event', E['EVENT'], 'workflow from', E['WORKFLOW_SHA'])
if E['EVENT'] == 'pull_request_target':
    if E['BASE'] == 'main': promotion(E['HEAD_REF'], E['HEAD_SHA'], E['HEAD_REPO'])
    print('ok')
else:
    branch = E['GROUP_BASE_REF'].removeprefix('refs/heads/')
    q = '''query($o:String!,$n:String!,$b:String!){repository(owner:$o,name:$n){mergeQueue(branch:$b){entries(first:50){nodes{
      position state headCommit{oid} baseCommit{oid} pullRequest{number headRefName headRefOid reviewDecision headRepository{nameWithOwner}}}}}}}'''
    o, n = E['REPO'].split('/')
    got = json.loads(sh('gh', 'api', 'graphql', '-f', 'query=' + q, '-f', 'o=' + o, '-f', 'n=' + n, '-f', 'b=' + branch))
    entries = got['data']['repository']['mergeQueue']['entries']['nodes']
    print(json.dumps(entries, indent=1))
    sh('git', 'fetch', '-q', 'origin', E['GROUP_SHA'])
    parents = sh('git', 'log', '-1', '--format=%P', E['GROUP_SHA']).split()
    print('group', E['GROUP_SHA'], 'base', E['GROUP_BASE_SHA'], 'parents', parents)
    if branch == 'main':
        mine = [e for e in entries if (e['headCommit'] or {}).get('oid') == E['GROUP_SHA']]
        need(len(mine) == 1, f'{len(mine)} queue entries for this group')
        pr = mine[0]['pullRequest']
        promotion(pr['headRefName'], pr['headRefOid'], pr['headRepository']['nameWithOwner'])
        need(pr['reviewDecision'] == 'APPROVED', 'not approved')
        need(parents == [E['GROUP_BASE_SHA'], pr['headRefOid']], 'the parents are not main and the snapshot')
        need(sh('git', 'rev-parse', E['GROUP_SHA'] + '^{tree}') == sh('git', 'rev-parse', pr['headRefOid'] + '^{tree}'),
             'the merged content is not the snapshot')
    print('ok')
