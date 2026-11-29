#!/usr/bin/env python3
"""Write artifact/CAMPAIGNS.md: one line per campaign behind a paper number.

Every count is computed here or read from manuscript/generated/*macros.tex (the values the paper prints); none is
typed. Records: non-empty JSONL lines in the raw files, pilot files left out (they never enter a number). Valid:
the macro the paper prints. Excluded: attempted minus valid when the macro prints valid/attempted, the per-reason
counts of results/derived/e2_validity.csv for the policy campaign, and records without a result for the boundary
campaign; elsewhere the reason column names the rule. Run from artifact/ after the Makefile's render step.
"""
import csv, glob, json, re
from collections import Counter
from pathlib import Path

A = Path(__file__).resolve().parents[1]
GEN = A.parent / 'manuscript/generated'
MAC = {m.group(1): m.group(2) for f in sorted(GEN.glob('*macros.tex'))
       for m in re.finditer(r'\\newcommand\{\\(\w+)\}\{(.*?)\\xspace\}', f.read_text(encoding='utf-8'))}
RAW, REV, FU, PH = 'results/raw/', 'results/revision-20261115/', 'results/followup-20261116/', 'results/physical-*/'

# name, paper tables (labels), macros, raw globs (relative to artifact/), script, valid macro(s), exclusion rule
C = [
    ('Source coverage (emulators)', 'tab:coverage, tab:allcands, tab:latency', 'EOneTrials, EOneApiTrials',
     [RAW + 'e1_coverage_*.jsonl', RAW + 'e1api35_*.jsonl'], 'scripts/analyze.py e1', ['EOneTrials', 'EOneApiTrials'],
     'callback samples spanning host sleep (above 60 s) dropped: LatDropped'),
    ('Optimistic policy campaign (emulators)', 'tab:summary, tab:policy, tab:trial, tab:gaps, tab:sig, tab:persource, tab:cost, fig:age',
     'ETwoBg, ETwoFg, ETwoApi', [RAW + 'e2v3_*.jsonl'], 'scripts/analyze.py e2', ['ETwoBg', 'ETwoFg', 'ETwoApi'], 'E2V3'),
    ('Policy campaign, round 1, holds from 0 to 4 s (emulators)', 'short-hold condition of the policy tables', 'ETwoRone, Rone*',
     [RAW + 'round1/e2_*.jsonl'], 'scripts/analyze.py e2', ['ETwoRone'], 'E2R1'),
    ('Action boundary (emulators)', 'tab:boundary', 'EThreeTrials, Bnd*, Bin*, CteMs', [RAW + 'e3v2_*.jsonl'],
     'scripts/analyze.py e3', ['EThreeTrials'], 'E3'),
    ('Pitfalls: SMS ids, mtime, clock (emulators)', 'tab:phys-pitfalls (emulator column)', 'SmsReuse*, Mtime*, Clock*',
     [RAW + 'e6_pitfalls.jsonl', RAW + 'e6v2_*.jsonl'], 'scripts/analyze.py e6', [], 'every record counts'),
    ('Derived-fact cost model (emulator, local LLM)', 'tab:e8', 'EightTrials', [RAW + 'e8_*.jsonl'],
     'scripts/analyze.py e8', ['EightTrials'], 'every record counts'),
    ('Long frozen holds (emulators)', 'tab:frozen', 'NineStayedA/B, NineDiedA/B', [RAW + 'e9_frozen_*.jsonl'],
     'scripts/analyze.py e9', [], 'holds that left the frozen state are reported, not dropped'),
    ('Scale (emulator)', 'tab:scale', 'Scale*', [RAW + 'e12_scale.jsonl'], 'scripts/analyze.py e12', [], 'every record counts'),
    ('Unbatched host helper (emulator)', 'tab:host', 'e13 macros', [RAW + 'e13_host_*.jsonl'], 'scripts/analyze.py e13', [],
     'every record counts'),
    ('Cooperative reference provider', 'section Cooperative conformance', 'RevReference, RevReferenceRace, RevActionResidual',
     [REV + 'reference-emulator-*-final.jsonl'], 'revision/oracle.py', ['RevReference'], 'REV'),
    ('Stock anchoring race (emulators)', 'tab:phys-race (emulator cells)', 'RevStock, PhysRaceEmuStampedStale',
     [REV + 'stock-emulator-*.jsonl'], 'revision/oracle.py', ['RevStock'], 'REV'),
    ('Rapid call-log ticks', 'section Anchoring counterexamples', 'RevTickTrials, RevTickPairs, RevTickHits',
     [REV + 'tick-emulator-*.jsonl'], 'revision/oracle.py', ['RevTickTrials'], 'REV'),
    ('Matched host transport', 'tab:checks-host', 'RevHost', [REV + 'host-emulator-*.jsonl'], 'revision/oracle.py',
     ['RevHost'], 'REV'),
    ('Supplemental fallback tests', 'section Anchoring counterexamples', 'RevSupplement',
     [REV + 'supplement-final-emulator-*.jsonl'], 'revision/oracle.py', ['RevSupplement'], 'REV'),
    ('Deployment callbacks (emulators)', 'tab:deploy', 'FollowA*, FollowB*', [FU + 'deploy-emulator-*.jsonl'],
     'followup/analyze.py', [], 'FU'),
    ('Resumed LLM tasks (emulator)', 'tab:agent-tasks', 'TaskArmN, TaskPair*', [FU + 'agent-tasks.jsonl'],
     'followup/analyze.py', ['TaskArmN'], 'FU; each record holds three arms'),
    ('Pixel 8: callbacks', 'tab:phys-deploy, tab:phone-results', 'PhysDeploy*', [PH + 'deploy*.jsonl'],
     'physical/analyze_phys.py deploy()', ['PhysDeployTrials'], 'caption of tab:phys-deploy (frozen trials need the freezer on)'),
    ('Pixel 8: gaps', 'tab:phys-gaps', 'PhysGap*', [PH + 'gaps-*.jsonl'], 'physical/analyze_phys.py gaps()', ['PhysGapTrials'],
     'emulator validity rules (scripts/analyze.py valid); freezer gaps need the freezer on; superseded reruns'),
    ('Pixel 8: source coverage', 'tab:phys-coverage', 'PhysCoverageTrials', [PH + 'coverage-*.jsonl'],
     'physical/analyze_phys.py coverage()', ['PhysCoverageTrials'], 'every trial counts'),
    ('Pixel 8: anchoring race', 'tab:phys-race', 'PhysRace*', [PH + 'stock-*.jsonl'], 'physical/analyze_phys.py race()',
     ['PhysRaceTrials'], 'every trial counts'),
    ('Pixel 8: frozen holds', 'tab:phys-frozen', 'PhysFrozen*', [PH + 'frozen-*.jsonl'], 'physical/analyze_phys.py frozen()',
     ['PhysFrozenHolds'], 'holds are reported with their outcome'),
    ('Pixel 8: batched host helper', 'tab:phys-host', 'PhysHost*', [PH + 'host-*.jsonl'], 'physical/analyze_phys.py host_order()',
     ['PhysHostTrials'], 'every trial counts'),
    ('Pixel 8: continuous writes', 'tab:phys-continuous', 'PhysCont*', [PH + 'continuous-*.jsonl'],
     'physical/analyze_phys.py, physical/b7_continuous.py', ['PhysContTrials'], 'ambiguous instants reported as their own column'),
    ('Pixel 8: Contacts reset', 'tab:phone-results', 'PhysReset*', [PH + 'contacts-reset-*.jsonl'],
     'physical/analyze_phys.py reset()', ['PhysResetTrials'], 'every trial counts'),
    ('Pixel 8: action boundary', 'tab:phys-boundary', 'PhysBnd*, PhysCteMs', [PH + 'boundary*.jsonl'],
     'physical/analyze_phys.py boundary()', ['PhysBoundaryTrials'], 'rule in boundary() (EvCheck validator, missing effect row); excluded rows of tab:phys-boundary'),
    ('Pixel 8: pitfalls', 'tab:phys-pitfalls', 'PhysMtimeSame, PhysClock*', [PH + 'pitfalls-*.jsonl'],
     'physical/analyze_phys.py pitfalls()', ['PhysClockTrials'], 'clock trials; mtime trials are the denominator of PhysMtimeSame; SMS not run on the phone'),
    ('Galaxy S25: callbacks', 'tab:phys-samsung, tab:phone-results', 'PhysSamsungDeploy*', [PH + 'b13-galaxys25-deploy*.jsonl'],
     'physical/analyze_phys.py deploy()', ['PhysSamsungDeployTrials'], 'as Pixel 8 callbacks'),
    ('Galaxy S25: gaps, boundary, race', 'tab:phys-s25', 'PhysSamsungGap*, PhysSamsungBnd*, PhysSamsungRace*',
     [PH + 'b13-galaxys25-gaps-*.jsonl', PH + 'b13-galaxys25-boundary*.jsonl', PH + 'b13-galaxys25-stock-*.jsonl'],
     'physical/analyze_phys.py', ['PhysSamsungGapTrials', 'PhysSamsungBoundaryTrials', 'PhysSamsungRaceTrials'],
     'as Pixel 8; stopped partial race run kept out of counts (PARTIAL)'),
    ('Pixel 9: callbacks and race', 'tab:phys-samsung, tab:phone-results', 'PhysNine*',
     [PH + 'b13-pixel9a16-deploy*.jsonl', PH + 'b13-pixel9a16-stock-*.jsonl'], 'physical/analyze_phys.py',
     ['PhysNineDeployTrials'], 'as Pixel 8 callbacks'),
    ('Pixel 8a: callbacks, race, cost, scale, Doze, clock', 'tab:phys-eighta, tab:phys-eighta-scale, tab:phone-results', 'PhysEightA*',
     [PH + 'b13-pixel8aa17-*.jsonl', PH + 'phys-[gl]1*-pixel8aa17-*.jsonl'], 'physical/analyze_phys.py',
     ['PhysEightADeployTrials', 'PhysEightADozeTrials', 'PhysEightAClockTrials', 'PhysEightACostDecisions'],
     'as Pixel 8; SMS writes did not persist, so no SMS number'),
    ('Pixel 8a: MediaStore bracket', 'tab:phys-bracket', 'PhysBkt*', [PH + 'phys-g24-*-bracket-*.jsonl'],
     'physical/analyze_phys.py bracket()', ['PhysBktN'], 'records with an error stay out'),
    ('Pixel 8a: photo-album task', 'tab:phys-task', 'PhysTask*', [PH + 'phys-g25-*-task-*.jsonl'],
     'physical/analyze_phys.py task()', ['PhysTaskSteps'], 'steps per size; one record per size; steps with an error stay out'),
]


def files(globs):
    return sorted({f for g in globs for f in glob.glob(str(A / g)) if 'pilot' not in Path(f).name})


def records(fs):
    return sum(1 for f in fs for line in open(f, encoding='utf-8', errors='replace') if line.strip())


def kn(s):
    m = re.fullmatch(r'(\d+)/(\d+)', s or '')
    return (int(m.group(1)), int(m.group(2))) if m else None


def excluded(rule, fs, valid):
    if rule in ('E2V3', 'E2R1'):
        c = Counter()
        for r in csv.DictReader(open(A / 'results/derived/e2_validity.csv', encoding='utf-8')):
            if r['protocol'] == rule[2:].lower() and r['reason'] != 'ok':
                c[r['reason']] += int(r['n'])
        return '%d (%s); rule: scripts/analyze.py valid' % (sum(c.values()), ', '.join('%s %d' % x for x in sorted(c.items())) or 'none')
    if rule == 'E3':
        n = sum(1 for f in fs for line in open(f, encoding='utf-8') if line.strip() and not json.loads(line).get('res'))
        return '%d records without a result' % n
    if rule.startswith(('REV', 'FU')):
        d = REV if rule.startswith('REV') else FU
        ex = [x for x in json.load(open(A / d / 'exclusions.json', encoding='utf-8')) if isinstance(x, dict)]
        stem = Path(fs[0]).name.split('-')[0] if fs else '?'      # campaign family: reference, stock, tick, host, ...
        keep = [x for x in ex if Path(x.get('path', '')).name.startswith(stem) and re.search('superseded|replaced|excluded', x.get('status', ''))]
        return '%d retained superseded or excluded %s files (%sexclusions.json)%s' % (len(keep), stem, d, rule[len('REV' if d == REV else 'FU'):])
    pairs = [kn(MAC.get(v)) for v in valid]
    if pairs and all(pairs):
        return '%d; %s' % (sum(n - k for k, n in pairs), rule)
    ints = [MAC.get(v, '') for v in valid]
    if ints and all(x.isdigit() for x in ints) and sum(map(int, ints)) == records(fs):
        return '0; %s' % rule
    return rule


def main():
    out = ['# Campaigns behind the paper',
           '',
           'Generated by `scripts/campaigns.py` from the raw logs and `manuscript/generated/*macros.tex`; do not edit.',
           'Records: non-empty JSONL lines in the raw files (pilot files excluded; a record may be a trial, a probe or a',
           'setup line). Valid: what the paper prints (macro name = value). Tables are given by LaTeX label.',
           '',
           '| Campaign | Paper | Raw logs | Script | Records | Valid (paper) | Excluded, reason |',
           '|---|---|---|---|---|---|---|']
    for name, tabs, macs, globs, script, valid, rule in C:
        fs = files(globs)
        v = ', '.join('%s = %s' % (x, MAC.get(x, 'missing')) for x in valid) or 'see macros'
        out.append('| %s | %s; %s | %s (%d files) | `%s` | %d | %s | %s |' % (
            name, tabs, macs, ', '.join('`%s`' % g for g in globs), len(fs), script, records(fs), v, excluded(rule, fs, valid)))
    assert not any('= missing' in l for l in out), [l[:60] for l in out if '= missing' in l]   # a renamed macro
    (A / 'CAMPAIGNS.md').write_text('\n'.join(out) + '\n', encoding='utf-8', newline='\n')
    print('wrote CAMPAIGNS.md, %d campaigns' % len(C))


if __name__ == '__main__':
    main()
