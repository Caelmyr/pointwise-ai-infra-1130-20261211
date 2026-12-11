"""Fixed-seed sensor traces and measured runs for a workbench operator."""

from contextlib import closing
from random import Random
from statistics import median
from time import perf_counter_ns

from .. import correlate, motor, register, sleeve
from ..db import connect, count, packed
from .rehearse import sample, scan


def generated(width, seed):
    rng = Random(seed)
    samples = []
    for side in ('master', 'camera'):
        for slot in range(width):
            if rng.randrange(8) != 0:
                samples.append(sample(side, slot, rng.randrange(-11, 12)))
    for side in ('master', 'camera'):
        if not any(row['side'] == side for row in samples):
            samples.append(sample(side, 0, 1))
    return samples


def chop(samples, rng):
    pending = list(samples)
    rng.shuffle(pending)
    pieces = []
    index = 0
    while index < len(pending):
        size = rng.randrange(1, 12)
        pieces.append(pending[index:index + size])
        index += size
    if pieces:
        pieces.append([None, pieces[-1][-1]])
    return pieces


def fanout(db, name, seed, width):
    seed = count(seed, 'seed', 0, 10_000_000)
    width = count(width, 'width', 2, 128)
    observations = generated(width, seed)
    baseline = scan(db, name, width, [observations])
    parts = chop(observations, Random(seed + 1))
    with closing(connect(':memory:')) as split:
        alt = scan(split, name, width, parts)
        coverage = correlate.overlap(split, name, baseline['tape']['peaks'][0])
    return dict(name=name, seed=seed, observations=len(observations), pieces=len(parts),
                same_basis=baseline['tape']['basis']==alt['tape']['basis'],
                same_tape=baseline['tape']['stamp']==alt['tape']['stamp'],
                same_peaks=baseline['tape']['peaks']==alt['tape']['peaks'], peak_coverage=coverage)


def benchmark(db, rounds):
    rounds = count(rounds, 'rounds', 1, 12)
    blocks = []
    for width in (24, 72):
        durations = []
        tape_lengths = []
        legs = []
        for seed in range(rounds):
            start = perf_counter_ns()
            with closing(connect(':memory:')) as scratch:
                samples = generated(width, seed)
                data = scan(scratch, 'sample', width, [samples])['tape']
                sleeve.mount(scratch, 'live', data)
                motor.boot(scratch, 'press', 'live', 0, 0, 1)
                actual = register.align(scratch, 'press', 'trial', 'shortest')
                legs.append(actual['travel'])
                tape_lengths.append(len(packed(data)))
            durations.append(perf_counter_ns() - start)
        blocks.append(dict(width=width, rounds=rounds, median_ns=int(median(durations)), largest_ns=max(durations),
                           maximum_bytes=max(tape_lengths), total_travel=sum(legs)))
    return dict(samples=blocks)
