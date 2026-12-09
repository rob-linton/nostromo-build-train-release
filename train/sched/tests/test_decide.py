#!/usr/bin/env python3
"""test_decide.py: unit tests of pick.py's PURE decision function (decide): state in, decision out. No file, host or
clock is touched: every input is built here.   python3 tests/test_decide.py"""
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pick  # noqa: E402

NOW = 1796500000


def host(slots, load5='20.0', cores=96, iowait=2, load1=None, tl=0, ok=True):
    """a host read: slots = {slot: holders} or {slot: (holders, deps, holder_age_min)}."""
    lines = []
    for x, v in slots.items():
        c, w, a = v if isinstance(v, tuple) else (v, 0, -1)
        lines.append('%s %s %s %s' % (x, c, w, a))
    if load5 is not None:
        lines.append('HOSTLOAD %s %s %s %s' % (load1 or load5, cores, iowait, load5))
    lines.append('TLCOUNT %s' % tl)
    if ok:
        lines.append('SLOTPICK-READ-OK')
    return '\n'.join(lines)


def run(args, i1=None, i2=None, env=None, ledger=None, now=NOW, inp_kw=None, hs_kw=None, lk_kw=None, alive=()):
    inp = pick.Inputs(args=args, env=env or {}, now0=now, real_now=float(now), ppid=4242, gppid='4241', **(inp_kw or {}))
    outs = {}
    if i1 is not None:
        outs['worker_a'] = (i1 if i1 != 'UNREAD' else None, now)
    if i2 is not None:
        outs['worker_b'] = (i2 if i2 != 'UNREAD' else None, now)
    hs = pick.HostState(outs=outs, **(hs_kw or {}))
    lk = pick.Locked(now=now, ledger=ledger, alive=lambda pd: pd in alive or pd == '777', **(lk_kw or {}))
    return pick.decide(inp, hs, lk)


def ledger_lines(d):
    return [e[1] for e in d.effects if e[0] == 'ledger']


def waiters(d):
    w = [e[1] for e in d.effects if e[0] == 'waiters']
    return w[-1] if w else None


NOPACE = {'SLOTPICK_HOST_GAP_S': '0', 'SLOTPICK_PICK_CHARGE': '0'}


class Choice(unittest.TestCase):
    def test_empty_slot_beats_a_held_one(self):
        d = run(['b', 'c', '9', '4'], host({'b': 1, 'c': 2}), host({'9': 0, '4': 1}), NOPACE)
        self.assertEqual((d.out, d.rc), ('9', 0))
        self.assertEqual(ledger_lines(d), ['9 %d' % NOW])
        self.assertEqual(d.info['host'], 'worker_b')
        self.assertIn('9 (score 0 min) [load5 worker_a=20.0 worker_b=20.0 hold 90] of queue/deps b=1/0 c=2/0 9=0/0 4=1/0 '
                      '[worker_c DB preference: 0/12 busy]', d.says())

    def test_tie_goes_to_list_order(self):
        d = run(['b', '4'], host({'b': 1}), host({'4': 1}), NOPACE)
        self.assertEqual(d.out, 'b')
        d = run(['4', 'b'], host({'b': 1}), host({'4': 1}), NOPACE)
        self.assertEqual(d.out, '4')

    def test_tie_goes_to_the_lower_load_host(self):
        d = run(['9', 'e'], host({'e': 0}, '50.0'), host({'9': 0}, '60.0'), NOPACE)
        self.assertEqual(d.out, 'e')

    def test_score_is_queue_times_job_minutes_plus_recent_picks(self):
        led = 'b %d\nb %d\n' % (NOW - 30, NOW - 100)          # one pick in the last 90 s counts as a waiter on b
        d = run(['b', 'c'], host({'b': 0, 'c': 1}), None, NOPACE, ledger=led)
        self.assertEqual(d.out, 'b')                           # 15 min each: list order
        d = run(['b', 'c'], host({'b': 1, 'c': 1}), None, NOPACE, ledger=led)
        self.assertEqual(d.out, 'c')                           # b: 30 min, c: 15 min
        self.assertTrue(any(s.startswith('c (score 15 min)') for s in d.says()))

    def test_cold_slot_penalty(self):
        env = dict(NOPACE, SLOTPICK_COLD_MIN='30')
        d = run(['b', 'c'], host({'b': (0, 10, -1), 'c': (1, 1500, -1)}), None, env)
        self.assertEqual(d.out, 'c')                           # cold empty b: 30 min; warm c with one job: 15 min

    def test_unreadable_host_is_warned_and_not_scored(self):
        d = run(['b', '9'], host({'b': 1}), 'UNREAD', NOPACE)
        self.assertEqual(d.out, 'b')
        self.assertIn("WARN: could not read worker_b's slot queues (2 tries); its slots 9 are NOT scored this pick", d.says())

    def test_nothing_readable_is_exit_3_and_no_slot(self):
        d = run(['b', '9'], 'UNREAD', 'UNREAD', NOPACE)
        self.assertEqual((d.out, d.rc), (None, 3))
        self.assertEqual(ledger_lines(d), [])

    def test_unknown_letters_and_terminated_host(self):
        d = run(['zz', 'b', '3b'], host({'b': 0}), None, NOPACE)
        self.assertEqual(d.out, 'b')
        self.assertIn("slotpick: ignoring unknown slot letter 'zz'", d.stderr_lines())
        self.assertTrue(any('TERMINATED' in s for s in d.stderr_lines()))
        d = run(['zz'], None, None, NOPACE)
        self.assertEqual((d.out, d.rc), (None, 0))

    def test_stale_holder_is_skipped_while_a_fresh_slot_exists(self):
        d = run(['b', '4'], host({'b': (1, 0, 120)}), host({'4': (2, 0, 5)}), NOPACE)
        self.assertEqual(d.out, '4')
        self.assertIn('skipping slots held over 45 min: b(120m)', d.says())
        d = run(['b', '4'], host({'b': (1, 0, 120)}), host({'4': (2, 0, 130)}), NOPACE)
        self.assertEqual(d.out, 'b')                           # every slot stale: all count


class HeavyAndHot(unittest.TestCase):
    def test_light_pick_leaves_heavy_slots_while_a_light_slot_is_empty(self):
        env = dict(NOPACE, SLOTPICK_HEAVY_SLOTS='c d', SLOTPICK_HEAVY_OK=' ')
        d = run(['c', 'd', 'e'], host({'c': 0, 'd': 0, 'e': 0}), None, env)
        self.assertEqual(d.out, 'e')
        self.assertIn('light pick: a light slot is empty, so heavy slots (c d) were not candidates', d.says())

    def test_heavy_pick_uses_only_the_heavy_lists(self):
        env = dict(NOPACE, SLOTPICK_HEAVY='1', SLOTPICK_HEAVY_SLOTS='c 4', SLOTPICK_HEAVY_OK='j')
        d = run(['e'], host({'c': 1, 'j': 0, 'e': 0}), host({'4': 1}), env)
        self.assertEqual(d.out, 'j')                           # the empty heavy-capable j (+1) beats the busy heavy slots
        env['SLOTPICK_HEAVY_OK'] = ' '
        d = run(['e'], host({'c': 1, 'e': 0}), host({'4': 0}), env)
        self.assertEqual(d.out, '4')

    def test_heavy_ok_loses_ties_to_a_reserved_heavy_slot(self):
        env = dict(NOPACE, SLOTPICK_HEAVY='1', SLOTPICK_HEAVY_SLOTS='c', SLOTPICK_HEAVY_OK='j')
        d = run([], host({'j': 0, 'c': 0}), None, env)
        self.assertEqual(d.out, 'c')

    def test_hot_host_costs_a_db_row_600_minutes(self):
        hot = host({'9': 0}, '20.0', iowait=63, load1='247.0')
        d = run(['9', 'f'], host({'f': 1}), hot, NOPACE)
        self.assertEqual(d.out, 'f')
        self.assertIn('HOT host worker_b (load 247.0 on 96 cores, iowait 63%): DB rows +600 min there', d.says())
        d = run(['9', 'f'], host({'f': 1}), hot, dict(NOPACE, SLOTPICK_DB='0'))
        self.assertEqual(d.out, '9')                           # a union is not penalised


class Filters(unittest.TestCase):
    def test_pause(self):
        d = run(['b'], inp_kw={'pause': 'disk 91%'})
        self.assertEqual((d.out, d.rc), ('PAUSED', 3))
        self.assertEqual(d.stderr_lines(), ['slotpick: PAUSED: disk (disk 91%)'])

    def test_avoid_and_avoid_db(self):
        hosts = (host({'b': 0}), host({'4': 1}))
        d = run(['b', '4'], *hosts, env=NOPACE, inp_kw={'avoid_db': 'worker_a'})
        self.assertEqual(d.out, '4')                           # a DB row (the default) avoids the DB-avoided host
        d = run(['b', '4'], *hosts, env=dict(NOPACE, SLOTPICK_DB='0'), inp_kw={'avoid_db': 'worker_a'})
        self.assertEqual(d.out, 'b')                           # a union does not
        d = run(['b', '4'], *hosts, env=dict(NOPACE, SLOTPICK_DB='0'), inp_kw={'avoid': 'worker_a'})
        self.assertEqual(d.out, '4')                           # the hand file applies to every pick
        d = run(['b', '4'], *hosts, env=NOPACE, inp_kw={'avoid': 'worker_a', 'avoid_db': 'worker_b'})
        self.assertEqual((d.out, d.rc), (None, 0))
        self.assertEqual(d.stderr_lines(), ['slotpick: every candidate host is in SLOTPICK-AVOID'])

    def test_exclusive_slot_is_never_offered(self):
        d = run(['b', '4'], host({'b': 0}), host({'4': 1}), NOPACE, inp_kw={'exclusive': '# c\nb gate-x owner alone\n'})
        self.assertEqual(d.out, '4')


class LoadHold(unittest.TestCase):
    def test_host_over_the_hold_is_not_a_candidate(self):
        d = run(['9', 'e'], host({'e': 0}, '50.0'), host({'9': 0}, '95.0'), NOPACE)
        self.assertEqual(d.out, 'e')
        self.assertIn('LOAD-HOLD 90: load5 worker_a=50.0 worker_b=95.0; over: worker_b', d.says())

    def test_every_host_over_is_hold_exit_4(self):
        hosts = (host({'e': 0}, '120.0'), host({'9': 0}, '100.0'))
        d = run(['9', 'e'], *hosts, env=NOPACE)
        self.assertEqual((d.out, d.rc), (None, 4))             # a direct caller never gets a slot named HOLD
        d = run(['9', 'e'], *hosts, env=dict(NOPACE, SLOTPICK_HOLD_OK='1'))
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertEqual(ledger_lines(d), [])
        self.assertIn('HOLD: LOAD-HOLD 90: load5 worker_a=120.0 worker_b=100.0; every read host is over: no start anywhere '
                      '(exit 4; retry next round)', d.says())
        d = run(['9', 'e'], *hosts, env=dict(NOPACE, SLOTPICK_HOLD_FALLBACK='1'))
        self.assertEqual((d.out, d.rc), ('9', 0))              # fallback: the lower host

    def test_hold_file_forms(self):
        hosts = (host({'e': 0}, '90.4'), host({'9': 0}, '95.0'))
        d = run(['9', 'e'], *hosts, env=NOPACE, hs_kw={'load_hold': '# hold at 80\n90.5\n'})
        self.assertEqual(d.out, 'e')
        self.assertTrue(any(s.startswith('LOAD-HOLD 90.5:') for s in d.says()))
        d = run(['9', 'e'], host({'e': 0}, '50.0'), host({'9': 0}, '95.0'), NOPACE, hs_kw={'load_hold': 'junk\n'})
        self.assertTrue(any(s.startswith('LOAD-HOLD 90:') for s in d.says()))
        d = run(['e'], host({'e': 0}, '0.9'), None, NOPACE, hs_kw={'load_hold': '0.2\n'})
        self.assertEqual(d.out, 'e')                           # never below 1
        d = run(['e'], host({'e': 0}, '1.1'), None, NOPACE, hs_kw={'load_hold': '0.2\n'})
        self.assertEqual(d.rc, 4)

    def test_four_field_hostload_uses_field_one(self):
        i2 = 'x\n9 0 0 -1\nHOSTLOAD 95.0 96 0\nTLCOUNT 0\nSLOTPICK-READ-OK'
        d = run(['9', 'e'], host({'e': 0}, '1.0'), i2, NOPACE)
        self.assertEqual(d.out, 'e')


class Pace(unittest.TestCase):
    def test_start_gap(self):
        led = 'e %d\n' % (NOW - 60)
        d = run(['e'], host({'e': 0}, '60.0'), None, ledger=led)
        self.assertEqual(d.rc, 4)
        self.assertIn('HOLD: PACE: worker_a(1 start(s) in the last 120s): no start anywhere (exit 4; retry next round)', d.says())
        d = run(['e'], host({'e': 0}, '60.0'), None, ledger='e %d\n' % (NOW - 120))
        self.assertEqual(d.out, 'e')                           # exactly 120 s ago is past the gap

    def test_a_ledger_with_no_final_newline_takes_this_calls_first_line_onto_its_last(self):
        # The picker appends each line it says to the ledger as it goes. On a ledger whose last line has no newline the
        # first line said lands on the END of that line, and a start there is no longer a start (its second field is not
        # a number). Found by the differential on 7 Dec (seed 91, scenario 278). A live ledger always ends in a newline.
        open_led = 'e %d' % (NOW - 60)                           # a start on worker_a 60 s ago, no newline
        hosts = (host({'e': 0}, '60.0'), host({'9': 0}, '95.0'))
        d = run(['9', 'e'], *hosts, ledger=open_led)             # LOAD-HOLD is said before the ledger is read
        self.assertEqual(d.out, 'e')                             # "e <t># <t> LOAD-HOLD ..." is not a start: no gap
        self.assertFalse(any('PACE' in s for s in d.says()))
        d = run(['9', 'e'], *hosts, ledger=open_led + '\n')      # the same ledger with its newline: the start counts
        self.assertEqual(d.rc, 4)
        self.assertTrue(any('worker_a(1 start(s) in the last 120s)' in s for s in d.says()))
        d = run(['e'], host({'e': 0}, '60.0'), None, ledger=open_led)   # nothing said before the read: the start counts
        self.assertEqual(d.rc, 4)
        self.assertTrue(any('worker_a(1 start(s) in the last 120s)' in s for s in d.says()))

    def test_the_same_at_the_scoring_read(self):
        # The first line said can also come AFTER the pacing read (a PACE line for the other host); the score then reads
        # the ledger again. There the merged field is compared as TEXT (awk: "<epoch>#" is not a number), so a pick on e
        # exactly 90 s ago, which is not "newer than 90 s" as a number, IS as text ("<t>#" sorts after "<t>"): e scores
        # one pick and b wins. With the final newline the pick is not counted, e ties with b and wins by list order.
        led = '9 %d\n' % (NOW - 30) + 'e %d' % (NOW - 90)
        hosts = (host({'e': 0, 'b': 0}, '10.0'), host({'9': 0}, '60.0'))
        d = run(['e', 'b', '9'], *hosts, ledger=led)
        self.assertTrue(any(s.startswith('PACE: worker_b(') for s in d.says()), d.says())
        self.assertEqual(d.out, 'b')
        d = run(['e', 'b', '9'], *hosts, ledger=led + '\n')
        self.assertEqual(d.out, 'e')
        d = run(['e', 'b'], host({'e': 0, 'b': 0}, '10.0'), None, ledger='e %d' % (NOW - 90))   # nothing said before the score
        self.assertEqual(d.out, 'e')

    def test_low_load_gap(self):
        d = run(['e'], host({'e': 0}, '10.0'), None, ledger='e %d\n' % (NOW - 30))
        self.assertEqual(d.out, 'e')                           # under load5 48 the gap is 20 s
        d = run(['e'], host({'e': 0}, '10.0'), None, ledger='e %d\n' % (NOW - 10))
        self.assertEqual(d.rc, 4)
        self.assertTrue(any('worker_a(1 start(s) in the last 20s)' in s for s in d.says()))

    def test_flat_charge(self):
        led = '9 %d\n' % (NOW - 200)
        d = run(['9', '4', 'e'], host({'e': 0}, '50.0'), host({'9': 0, '4': 0}, '85.0'), ledger=led)
        self.assertEqual(d.out, 'e')
        self.assertIn('PACE: worker_b(load5 85.0 + 1 pick(s) x 10 = 95.00 over hold 90)', d.says())
        self.assertEqual(d.info['charged'], {'worker_a': 0.0, 'worker_b': 10.0})
        led = ''.join('e %d\n' % (NOW - k) for k in (280, 260, 240))
        d = run(['e'], host({'e': 0}, '60.0'), None, ledger=led)
        self.assertEqual(d.out, 'e')                           # 60 + 3 x 10 = 90.00 is not over 90

    def test_paced_host_drops_out_and_the_other_host_picks(self):
        d = run(['e', '9'], host({'e': 0}, '60.0'), host({'9': 1}, '60.0'), ledger='e %d\n' % (NOW - 10))
        self.assertEqual(d.out, '9')
        self.assertIn('PACE: worker_a(1 start(s) in the last 120s)', d.says())

    def test_pace_fallback(self):
        d = run(['e'], host({'e': 0}, '60.0'), None, {'SLOTPICK_HOLD_FALLBACK': '1'}, ledger='e %d\n' % (NOW - 10))
        self.assertEqual((d.out, d.rc), ('e', 0))
        self.assertTrue(any(s.startswith('PACE-FALLBACK: worker_a(1 start(s) in the last 120s)') for s in d.says()))

    def test_prio_is_logged_and_pays(self):
        env = {'SLOTPICK_TAGHINT': 'q.sh cover85563'}
        d = run(['e'], host({'e': 0}, '60.0'), None, env, ledger='e %d\n' % (NOW - 10), lk_kw={'prio': '85563 gate\n'})
        self.assertEqual(d.rc, 4)
        self.assertTrue(any(s.startswith('PACE-PRIO: the launch names PRIO-PRS #85563') for s in d.says()))
        env = {'SLOTPICK_TAGHINT': 'q.sh cover855631 9f56c4e' + 'b' * 33}
        d = run(['e'], host({'e': 0}, '60.0'), None, env, lk_kw={'prio': '85563 gate\n'})
        self.assertFalse(any('PACE-PRIO' in s for s in d.says()))


class ChargeByKind(unittest.TestCase):
    CBK = '3 cover\n1.5 l9union # unions\n4 kind:tests-lane\nrevert-over 85\n'

    def test_pick_writes_its_charge_before_its_ledger_line(self):
        d = run(['e'], host({'e': 0}, '60.0'), None, {'SLOTPICK_TAGHINT': 'q.sh cover85563'}, lk_kw={'charge_by_kind': self.CBK})
        self.assertEqual(ledger_lines(d), ['# %d CHARGE e 3' % NOW, 'e %d' % NOW])
        d = run(['e'], host({'e': 0}, '60.0'), None, {'SLOTPICK_KIND': 'tests-lane'}, lk_kw={'charge_by_kind': self.CBK})
        self.assertEqual(ledger_lines(d)[0], '# %d CHARGE e 4' % NOW)
        d = run(['e'], host({'e': 0}, '60.0'), None, {'SLOTPICK_TAGHINT': 'other'}, lk_kw={'charge_by_kind': self.CBK})
        self.assertEqual(ledger_lines(d)[0], '# %d CHARGE e 10' % NOW)        # no match: the flat charge

    def test_effective_load_is_the_sum_of_the_charges(self):
        t = NOW - 200
        led = '# %d CHARGE e 3\ne %d\n# %d CHARGE f 1.5\nf %d\ne %d\n' % (t, t, t, t, t - 1)   # the last has no CHARGE line: flat 10
        d = run(['e'], host({'e': 0}, '75.0'), None, ledger=led, lk_kw={'charge_by_kind': self.CBK})
        self.assertEqual(d.out, 'e')                           # 75 + 14.5 = 89.50
        d = run(['e'], host({'e': 0}, '76.0'), None, ledger=led, lk_kw={'charge_by_kind': self.CBK})
        self.assertEqual(d.rc, 4)
        self.assertTrue(any('load5 76.0 + 3 pick(s) charged 14.50 by kind = 90.50 over hold 90' in s for s in d.says()))

    def test_revert_over_sets_the_file_aside_and_the_flat_charge_applies(self):
        d = run(['e'], host({'e': 0}, '86.0'), None, {'SLOTPICK_TAGHINT': 'cover1'}, lk_kw={'charge_by_kind': self.CBK})
        rev = [e for e in d.effects if e[0] == 'revert']
        self.assertEqual(len(rev), 1)
        self.assertEqual(rev[0][1], 'PICK-CHARGE-BY-KIND')
        self.assertEqual(rev[0][2], 'CHARGE-REVERT: worker_a load5 86.0 is over revert-over 85: rr/PICK-CHARGE-BY-KIND set '
                                    'aside; the flat charge 10 applies again')
        self.assertEqual(ledger_lines(d), ['e %d' % NOW])      # no CHARGE line: the flat charge again

    def test_hand_over_mode_never_reverts_it_faults(self):
        d = run(['e'], host({'e': 0}, '86.0'), None, lk_kw={'charge_by_kind': self.CBK}, inp_kw={'handover': True})
        self.assertEqual(d.fault, "SCHED-V3 overload: worker_a load5 86.0 over rr/PICK-CHARGE-BY-KIND's revert-over 85")
        self.assertFalse([e for e in d.effects if e[0] in ('revert', 'ledger')])
        d = run(['e'], host({'e': 0}, '86.0'), None, lk_kw={'pick_gap': 'gap 60\nrevert-over 85\n'}, inp_kw={'handover': True})
        self.assertEqual(d.fault, "SCHED-V3 overload: worker_a load5 86.0 over rr/PICK-GAP's revert-over 85")
        d = run(['e'], host({'e': 0}, '84.0'), None, lk_kw={'charge_by_kind': self.CBK}, inp_kw={'handover': True})
        self.assertIsNone(d.fault)
        self.assertEqual(d.out, 'e')


class PickGap(unittest.TestCase):
    def test_middle_gap_above_the_floor(self):
        led = 'e %d\n' % (NOW - 70)
        d = run(['e'], host({'e': 0}, '60.0'), None, ledger=led)
        self.assertEqual(d.rc, 4)                              # the default 120 s gap
        d = run(['e'], host({'e': 0}, '60.0'), None, ledger=led, lk_kw={'pick_gap': 'gap 60\n'})
        self.assertEqual(d.out, 'e')
        d = run(['e'], host({'e': 0}, '60.0'), None, ledger=led, lk_kw={'pick_gap': 'gap 60\nabove 55\n'})
        self.assertEqual(d.rc, 4)                              # over the "above" line the host keeps the default gap
        d = run(['e'], host({'e': 0}, '60.0'), None, ledger=led, lk_kw={'pick_gap': 'gap 10\n'})
        self.assertEqual(d.rc, 4)                              # under the low-load gap: ignored
        d = run(['e'], host({'e': 0}, '60.0'), None, ledger=led, lk_kw={'pick_gap': 'gap sixty\n'})
        self.assertEqual(d.rc, 4)                              # malformed: off

    def test_revert_over(self):
        d = run(['e'], host({'e': 0}, '86.0'), None, ledger='e %d\n' % (NOW - 70), lk_kw={'pick_gap': 'gap 60\nrevert-over 85\n'})
        rev = [e for e in d.effects if e[0] == 'revert']
        self.assertEqual(rev[0][1:3], ('PICK-GAP', 'GAP-REVERT: worker_a load5 86.0 is over revert-over 85: rr/PICK-GAP set '
                                                   'aside; the start gap is 120s again'))
        self.assertEqual(d.rc, 4)                              # this pick already uses the default gap


class TlCapAndLoadWeight(unittest.TestCase):
    def test_tl_cap(self):
        env = dict(NOPACE, SLOTPICK_KIND='tests-lane')
        hosts = (host({'e': 0}, tl=2), host({'9': 1}, tl=1))
        d = run(['e', '9'], *hosts, env=env, hs_kw={'tl_cap': '2\n'})
        self.assertEqual(d.out, '9')
        self.assertIn('TL-CAP: worker_a(2/2): no more check-tests-lane rows there', d.says())
        d = run(['e', '9'], *hosts, env=env, hs_kw={'tl_cap': '1\n'})
        self.assertEqual(d.rc, 4)
        self.assertTrue(any(s.startswith('HOLD: TL-CAP: worker_a(2/1) worker_b(1/1): every host') for s in d.says()))
        d = run(['e', '9'], *hosts, env=NOPACE, hs_kw={'tl_cap': '1\n'})
        self.assertEqual(d.out, 'e')                           # every other kind is unaffected
        d = run(['e', '9'], *hosts, env=dict(NOPACE, SLOTPICK_TAGHINT='q.sh l4tl85563a'), hs_kw={'tl_cap': '2\n'})
        self.assertEqual(d.out, '9')                           # the kind by its tag
        d = run(['e', '9'], *hosts, env=env, hs_kw={'tl_cap': 'junk\n'})
        self.assertEqual(d.out, 'e')                           # malformed: off

    def test_load_weight_for_heavy_picks(self):
        env = dict(NOPACE, SLOTPICK_HEAVY='1', SLOTPICK_HEAVY_SLOTS='c 4', SLOTPICK_HEAVY_OK=' ')
        hosts = (host({'c': 0}, '68.0'), host({'4': 1}, '54.0'))
        d = run([], *hosts, env=env)
        self.assertEqual(d.out, 'c')                           # without the file the score (queue minutes) decides
        d = run([], *hosts, env=env, lk_kw={'load_weight': '10\n'})
        self.assertEqual(d.out, '4')
        self.assertTrue(any(s.startswith('LOAD-WEIGHT: heavy pick: worker_a is more than 10 over the other host') for s in d.says()))
        d = run([], *hosts, env=env, lk_kw={'load_weight': '20\n'})
        self.assertEqual(d.out, 'c')
        d = run(['c', '4'], *hosts, env=NOPACE, lk_kw={'load_weight': '10\n'})
        self.assertEqual(d.out, 'c')                           # a light pick is untouched
        d = run(['c', '4'], *hosts, env=dict(NOPACE, SLOTPICK_TAGHINT='gs13lab x'), lk_kw={'load_weight': '10 gs13lab\n'})
        self.assertEqual(d.out, '4')                           # the optional ERE also counts as heavy


def wline(wid, cls, enq_ago, seen_ago=0, pid='777', lw='0', hint='h'):
    return '\t'.join((wid, str(cls), str(NOW - enq_ago), str(NOW - seen_ago), pid, lw, hint))


class Ordered(unittest.TestCase):
    CLASSES = {'class-release.txt': '111\ntag:gatedr36\n', 'class-members.txt': '222\n', 'class-onething.txt': '333\n'}

    def call(self, wid, hint, wfile, env=None, ledger=None, load='20.0', **kw):
        e = dict(NOPACE, SLOTPICK_WAITER_ID=wid, SLOTPICK_TAGHINT=hint, SLOTPICK_HOLD_OK='1', SLOTPICK_WAITER_PID='778')
        e.update(env or {})
        inp_kw = {'ordered': True, 'class_files': self.CLASSES}
        inp_kw.update(kw)
        return run(['b', 'c'], host({'b': 0, 'c': 1}, load), None, e, ledger=ledger, inp_kw=inp_kw,
                   lk_kw={'waiters': wfile}, alive=('778',))

    def test_classes(self):
        for hint, cls in (('x #111', 1), ('x #222', 2), ('x #333', 3), ('x #555', 5), ('', 5), ('gatedr36 #int', 1),
                          ('xgatedr36 #int', 5), ('queue-X-l9union.sh 85999 abc', 0), ('queue-X-chatfull.sh abc', 5),
                          ('q.sh cover 85563', 5), ('q.sh 0111', 1)):
            d = self.call('w', hint, None)
            self.assertEqual(d.info['class'], cls, hint)

    def test_lane6_hint_number_cases(self):
        # lane 6's 15 cases (/tmp/lane_six/hinttest/run.sh, 9 Dec 07:07Z; release 86100 and tag:l3xl, members 85833, no class-4
        # cache), each with the class its new slotpick.sh answers: the engine must answer the same.
        files = {'class-release.txt': '86100  # test\ntag:l3xl  # test\n', 'class-members.txt': '85833\n', 'class-onething.txt': ''}
        for hint, cls in (('l3tls86100 check-tests-lane', 1), ('l6tls85833 check-tests-lane', 2),
                          ('l3tls86100 #86100 check-tests-lane', 1), ('l3tls86100 #85833', 2),
                          ('l3tls86100 85833 check-tests-lane', 2), ('l3xlr #39', 1), ('l4tls86069 check-tests-lane', 5),
                          ('l2c85694-099ea814-r check', 5), ('zz-9ffe241 check', 5), ('crall20261209 check', 5),
                          ('gatedr36 #int', 5), ('l1nsr #r40', 5),
                          ('queue-X-gaterow.sh 79ee5ecc12148f12356c697688773dbdb45fe335 cover86082g517c scripts/x.sh #86082', 5),
                          ('yk86100tl2 check-tests-lane', 1), ('queue-X-l9union.sh abc 86100', 0)):
            d = self.call('w', hint, None, class_files=files, hintnum='mode on\n')
            self.assertEqual(d.info['class'], cls, hint)

    def test_lane6_live_cases_with_the_switch_absent_or_observe(self):
        # the same 15 hints, as lane 6's LIVE slotpick.sh answers them (/tmp/lane_six/hinttest/live.txt): with
        # rr/SCHED-V3-HINTNUM absent or in observe the engine answers exactly that.
        files = {'class-release.txt': '86100  # test\ntag:l3xl  # test\n', 'class-members.txt': '85833\n', 'class-onething.txt': ''}
        live = (('l3tls86100 check-tests-lane', 5), ('l6tls85833 check-tests-lane', 5), ('l3tls86100 #86100 check-tests-lane', 1),
                ('l3tls86100 #85833', 2), ('l3tls86100 85833 check-tests-lane', 2), ('l3xlr #39', 1), ('l4tls86069 check-tests-lane', 5),
                ('l2c85694-099ea814-r check', 5), ('zz-9ffe241 check', 5), ('crall20261209 check', 5), ('gatedr36 #int', 5),
                ('l1nsr #r40', 5), ('queue-X-gaterow.sh 79ee5ecc12148f12356c697688773dbdb45fe335 cover86082g517c scripts/x.sh #86082', 5),
                ('yk86100tl2 check-tests-lane', 5), ('queue-X-l9union.sh abc 86100', 0))
        for sw in (None, 'mode observe\n', 'junk\n'):
            for hint, cls in live:
                d = self.call('w', hint, None, class_files=files, hintnum=sw)
                self.assertEqual(d.info['class'], cls, (sw, hint))

    def test_hintnum_params(self):
        self.assertIsNone(pick.hintnum_params(None))
        self.assertEqual(pick.hintnum_params(''), {'mode': 'observe'})
        self.assertEqual(pick.hintnum_params('mode on\n'), {'mode': 'on'})
        self.assertEqual(pick.hintnum_params('# mode on\nmode sideways\n'), {'mode': 'observe'})
        self.assertEqual(pick.hintnum_params('mode on#x\n'), {'mode': 'on'})

    def test_hint_number_edges(self):
        files = {'class-release.txt': '86100\n', 'class-members.txt': '', 'class-onething.txt': ''}
        for hint, cls in (('\tl3tls86100 x', 1), ('l3tls86100\nmore', 1), ('x1234567y86100 z', 1), ('86100-ab z', 1),
                          ('ab-86100 z', 5), ('l3tls861001 z', 5), (' ', 5), ('l3tls86100', 1), ('l3tls86100x #abc', 1)):
            d = self.call('w', hint, None, class_files=files, hintnum='mode on\n')
            self.assertEqual(d.info['class'], cls, repr(hint))

    def test_class_4_needs_a_fresh_cache_and_a_recent_ready_pr(self):
        import time
        upd = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(NOW - 3600))
        js = '[{"number": 444, "isDraft": false, "updatedAt": "%s"}]' % upd
        self.assertEqual(self.call('w', 'x #444', None, c4=(NOW - 60, js)).info['class'], 4)
        self.assertEqual(self.call('w', 'x #444', None, c4=(NOW - 1801, js)).info['class'], 5)      # a stale cache
        self.assertEqual(self.call('w', 'x #444', None, c4=None).info['class'], 5)
        self.assertEqual(self.call('w', 'x #444', None, c4=(NOW, js.replace('false', 'true'))).info['class'], 5)
        self.assertEqual(self.call('w', 'x #444', None, c4=(NOW, 'not json')).info['class'], 5)

    def test_class_order_then_age(self):
        wf = wline('w5', 5, 300) + '\n' + wline('w3', 3, 200) + '\n'
        d = self.call('w5', 'x #555', wf)
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertIn('WAIT: head is w3 (class 3, waiting 200s); you are w5 (class 5), 2th (ordered picker)', d.says())
        self.assertEqual(d.info['waiters_ahead'], 1)
        d = self.call('w2', 'x #222', wf)
        self.assertEqual(d.rc, 0)                              # the newest waiter, class 2, takes the start
        self.assertEqual([ln.split('\t')[0] for ln in waiters(d)], ['w5', 'w3'])   # and leaves the file
        wf = wline('a', 3, 300) + '\n' + wline('bb', 3, 200) + '\n'
        self.assertEqual(self.call('cc', 'c #333', wf).rc, 4)
        self.assertEqual(self.call('a', 'a #333', wf).rc, 0)

    def test_union_is_class_0_ahead_of_class_1(self):
        wf = wline('r1', 1, 600) + '\n'
        d = self.call('u1', 'queue-X-l9union.sh 85999 abc', wf)
        self.assertEqual(d.rc, 0)
        wf = wline('uw', 0, 30) + '\n'
        d = self.call('r2', 'x #111', wf)
        self.assertEqual(d.rc, 4)
        self.assertTrue(any(s.startswith('WAIT: head is uw (class 0') for s in d.says()))

    def test_ageing_moves_class_4_and_5_up_one(self):
        wf = wline('old5', 5, 10810) + '\n' + wline('y4', 4, 10) + '\n'
        d = self.call('y4', 'y #444', wf, env={'SLOTPICK_WAIT_LOG_S': '0'})
        self.assertTrue(any(s.startswith('WAIT: head is old5 (class 4') for s in d.says()))
        wf = wline('old3', 3, 99999) + '\n' + wline('n2', 2, 10) + '\n'
        self.assertEqual(self.call('n2', 'n #222', wf).rc, 0)  # class 3 never ages up

    def test_upsert_keeps_the_first_enqueue_time_and_prunes(self):
        wf = '\n'.join((wline('me', 5, 500, 30, lw='7'), wline('stale', 1, 600, 121), wline('dead', 1, 600, 0, pid='999'),
                        'junk line', wline('other', 5, 400))) + '\n'
        d = self.call('me', 'x #555', wf, ledger='b %d\n' % (NOW - 10), env={'SLOTPICK_HOST_GAP_S': '120'}, load='60.0')
        w = waiters(d)
        self.assertEqual([ln.split('\t')[0] for ln in w], ['other', 'me'])
        self.assertEqual(w[1], '\t'.join(('me', '5', str(NOW - 500), str(NOW), '778', '7', 'x #555')))

    def test_head_fastpoll_only_for_the_head_that_asks(self):
        kw = dict(ledger='b %d\n' % (NOW - 10), env={'SLOTPICK_HOST_GAP_S': '120', 'SLOTPICK_FASTPOLL_OK': '1'}, load='60.0')
        d = self.call('h', 'x #555', None, **kw)
        self.assertEqual((d.out, d.rc), ('HOLD-FASTPOLL', 4))
        self.assertTrue(d.says()[-1].endswith('; HEAD-FASTPOLL: h is the head (class 5), re-poll in 5 s'))
        kw['env'] = {'SLOTPICK_HOST_GAP_S': '120'}
        self.assertEqual(self.call('h', 'x #555', None, **kw).out, 'HOLD')
        kw['env'] = {'SLOTPICK_HOST_GAP_S': '120', 'SLOTPICK_FASTPOLL_OK': '1'}
        d = self.call('h', 'x #555', wline('first', 1, 50) + '\n', **kw)
        self.assertEqual(d.out, 'HOLD')                        # not the head

    def test_wait_line_is_logged_once_a_minute(self):
        wf = wline('w3', 3, 200) + '\n' + wline('me', 5, 100, lw=str(NOW - 30)) + '\n'
        d = self.call('me', 'x #555', wf)
        self.assertEqual(d.rc, 4)
        self.assertFalse(any(s.startswith('WAIT:') for s in d.says()))
        wf = wline('w3', 3, 200) + '\n' + wline('me', 5, 100, lw=str(NOW - 60)) + '\n'
        d = self.call('me', 'x #555', wf)
        self.assertTrue(any(s.startswith('WAIT:') for s in d.says()))
        self.assertEqual(waiters(d)[-1].split('\t')[5], str(NOW))

    def test_load_hold_still_upserts_the_waiter(self):
        d = self.call('me', 'x #555', None, load='120.0')
        self.assertEqual((d.out, d.rc), ('HOLD', 4))
        self.assertEqual([ln.split('\t')[0] for ln in waiters(d)], ['me'])

    def test_flag_off_touches_no_waiter_state(self):
        d = run(['b'], host({'b': 0}), None, dict(NOPACE, SLOTPICK_WAITER_ID='x'), lk_kw={'waiters': wline('w1', 1, 5) + '\n'})
        self.assertEqual(d.out, 'b')
        self.assertIsNone(waiters(d))
        self.assertIsNone(d.info['class'])


class Effects(unittest.TestCase):
    def test_order_of_a_pick(self):
        d = run(['9'], None, host({'9': 0}), NOPACE)
        kinds = [e[0] for e in d.effects]
        self.assertEqual(kinds, ['say', 'ledger', 'trim', 'say'])      # light-pick line, the pick, the trim, the summary

    def test_decide_is_pure(self):
        import builtins
        real_open, calls = builtins.open, []
        builtins.open = lambda *a, **k: calls.append(a) or real_open(*a, **k)
        try:
            a = run(['b', 'c', '9', '4'], host({'b': 1, 'c': 2}), host({'9': 0, '4': 1}), NOPACE, ledger='b 1\n')
            b = run(['b', 'c', '9', '4'], host({'b': 1, 'c': 2}), host({'9': 0, '4': 1}), NOPACE, ledger='b 1\n')
        finally:
            builtins.open = real_open
        self.assertEqual(calls, [])
        self.assertEqual((a.out, a.rc, a.effects), (b.out, b.rc, b.effects))


class ShellSemantics(unittest.TestCase):
    def test_awk_comparisons(self):
        self.assertEqual(pick.awk_cmp('0111', '111'), 0)       # both look numeric: compared as numbers
        self.assertEqual(pick.awk_cmp('111', '111.0'), 0)
        self.assertNotEqual(pick.awk_cmp('w1', 'w01'), 0)      # strings
        self.assertEqual(pick.awk_cmp('0x10', '16'), -1)       # hex is not a number in awk: a string comparison
        self.assertEqual(pick.awk_num('3abc'), 3.0)
        self.assertEqual(pick.awk_num('abc'), 0.0)
        self.assertEqual(pick.awk_fmt(4.0), '4')
        self.assertEqual(pick.awk_fmt(3.5), '3.5')

    def test_bash_arithmetic_and_test(self):
        self.assertEqual(pick.arith('010'), 8)                 # a leading 0 is octal in $(( ))
        self.assertEqual(pick.arith('120'), 120)
        self.assertEqual(pick.test_int('010'), 10)             # but decimal in [ -gt ]
        self.assertIsNone(pick.test_int('1.5'))
        self.assertIsNone(pick.test_int(''))

    def test_read_and_splitting(self):
        self.assertEqual(pick.read_fields('HOSTLOAD 1.0 96 0', 5), ['HOSTLOAD', '1.0', '96', '0', ''])
        self.assertEqual(pick.read_fields('a b c d e f', 4), ['a', 'b', 'c', 'd e f'])
        self.assertEqual(pick.read_fields('id\t5\t1\t2\t3\t0\th with\ttab', 7, '\t'), ['id', '5', '1', '2', '3', '0', 'h with\ttab'])
        self.assertEqual(pick.terminated_lines('a\nb'), ['a'])  # `while read` skips a last line with no newline
        self.assertEqual(pick.awk_records('a\nb'), ['a', 'b'])  # awk does not

    def test_ere(self):
        self.assertTrue(pick.ere_search('[[:space:]]x[[:space:]]', ' x '))
        self.assertTrue(pick.ere_search('cover[0-9]+', ' q.sh cover85563 '))
        self.assertFalse(pick.ere_search('a(b', ' a(b '))      # an invalid pattern never matches (bash: exit 2)


if __name__ == '__main__':
    unittest.main()
