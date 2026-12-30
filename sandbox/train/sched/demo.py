"""Four deterministic decisions using the local scheduler, without applying effects."""
import json

from .pick import HostState, Inputs, Locked, decide


NOW = 20_000


def snapshot():
    # Each slot line contains its ID, queue depth, dependency count and holder age.
    # The four load fields are one-minute load, core count, I/O wait and five-minute load.
    return HostState(outs={
        'worker-a': ('e 1 0 2\nHOSTLOAD 52 80 0 50\nSUITECOUNT 0', NOW),
        'worker-b': ('9 0 0 -1\nHOSTLOAD 69 80 0 66\nSUITECOUNT 0', NOW),
    })


def placement(mode, age):
    request = Inputs(args=['e', '9'], env={'PICK_HOLD_OK': '1'}, now0=NOW)
    state = Locked(now=NOW, ledger=f'e {NOW - age}\n', place=f'mode {mode}\n')
    return decide(request, snapshot(), state)


def priority_floor():
    request = Inputs(args=['e', '9'], now0=NOW, ordered=True, env={
        'PICK_WAITER_ID': 'older', 'PICK_WAITER_PID': '2', 'PICK_TAGHINT': 'compile',
    })
    # Waiters are tab-separated. Each has an ID, class, enqueue time, last seen
    # time, caller ID, last diagnostic time and hint.
    state = Locked(
        now=NOW,
        alive=lambda caller: caller in ('1', '2'),
        waiters=(
            f'newer\t2\t{NOW - 60}\t{NOW - 3}\t1\t0\tpriority\n'
            f'older\t5\t{NOW - 7500}\t{NOW - 3}\t2\t0\tcompile\n'
        ),
        ledger=f'e {NOW - 600}\n9 {NOW - 400}\n',
        floor='mode on\nevery 3\nover 7200\n',
    )
    return decide(request, snapshot(), state)


def examples():
    for mode, age in (('observe', 24), ('on', 24), ('on', 8)):
        decision = placement(mode, age)
        policy = decision.info['place']
        yield {
            'rule': 'placement', 'mode': mode, 'start_age_s': age,
            'projected': {name: item['pl'] for name, item in policy['hosts'].items()},
            'policy_choice': policy['would'], 'host': decision.info['host'],
            'result': decision.out, 'rc': decision.rc, 'pace': decision.info['pace'],
        }
    decision = priority_floor()
    yield {
        'rule': 'priority floor', 'mode': 'on', 'class': decision.info['class'],
        'waiters_ahead': decision.info['waiters_ahead'], 'host': decision.info['host'],
        'result': decision.out, 'rc': decision.rc,
        'turn': next(line for line in decision.says() if line.startswith('FLOOR-TURN')),
    }


if __name__ == '__main__':
    print(json.dumps(list(examples()), indent=2))
