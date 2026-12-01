"""Logical cabinet options. MAME starwars (not ESB), 10D and 10EF.
Default settings deliberately retain the 17-May-1983 SWOPTS recommendation.
"""
import argparse

DIFFICULTIES = ('easy', 'moderate', 'hard', 'hardest')
BONUS_COINS = {'none': (0, 0), '2:1': (2, 1), '4:2': (4, 2),
               '3:1': (3, 1), '4:1': (4, 1), '5:1': (5, 1)}
COIN_UNITS = {'1:2': 4, '1:1': 2, '2:1': 1}
DEFAULT_OPTIONS = dict(shields=8, difficulty=1, free_play=False, coinage='1:1',
                       bonus_shields=1, attract_music=True, coin_a=1, coin_b=1,
                       bonus_coin_adder='none', freeze=False, service_mode=False)


def difficulty(value):
    s = str(value).lower()
    if s in DIFFICULTIES:
        return DIFFICULTIES.index(s)
    if s in ('0','1','2','3'):
        return int(s)
    raise argparse.ArgumentTypeError('choose easy/moderate/hard/hardest or 0/1/2/3')


def add_arguments(ap):
    ap.add_argument('--shields', '--starting-shields', type=int, choices=range(6,10), default=8)
    ap.add_argument('--difficulty', type=difficulty, default=1, metavar='LEVEL',
                    help='easy/0, moderate/1, hard/2, hardest/3 (default moderate)')
    pay = ap.add_mutually_exclusive_group()
    pay.add_argument('--coins', action='store_true', help='coin mode (default)')
    pay.add_argument('--free', '--free-play', action='store_true', help='free play')
    ap.add_argument('--coinage', choices=('1:2','1:1','2:1','free'), default='1:1', help='coins:credits')
    ap.add_argument('--bonus-shields', type=int, choices=range(4), default=1)
    music = ap.add_mutually_exclusive_group()
    music.add_argument('--demo-sounds', choices=('on','off'), default='on', help='periodic attract music')
    music.add_argument('--no-attract-music', action='store_true', help='alias for --demo-sounds off')
    ap.add_argument('--coin-a', type=int, choices=(1,2), default=1, help='left coin multiplier (key 5)')
    ap.add_argument('--coin-b', type=int, choices=(1,4,5,6), default=1, help='right coin multiplier (key 6)')
    ap.add_argument('--bonus-coin-adder', choices=tuple(BONUS_COINS), default='none', help='paid unit coins:bonus unit coins')
    ap.add_argument('--freeze', nargs='?', const='on', choices=('on','off'), default='off', help='freeze game; trigger edge steps one 20 Hz tick')
    ap.add_argument('--service-mode', nargs='?', const='on', choices=('on','off'), default='off', help='Python read-only cabinet diagnostic screen (not hardware self-test)')
    ap.add_argument('--show-dips', action='store_true', help='print effective cabinet options and exit')


def from_args(args):
    if args.coins and args.coinage == 'free':
        raise ValueError('--coins conflicts with --coinage free')
    return dict(shields=args.shields, difficulty=args.difficulty, free_play=args.free or args.coinage=='free',
                coinage='1:1' if args.coinage=='free' else args.coinage, bonus_shields=args.bonus_shields,
                attract_music=args.demo_sounds=='on' and not args.no_attract_music,
                coin_a=args.coin_a, coin_b=args.coin_b, bonus_coin_adder=args.bonus_coin_adder,
                freeze=args.freeze=='on', service_mode=args.service_mode=='on')


def describe(opts):
    onoff=lambda b:'ON' if b else 'OFF'
    return [('STARTING SHIELDS',str(opts['shields'])),('DIFFICULTY',DIFFICULTIES[opts['difficulty']].upper()),
            ('BONUS SHIELDS',str(opts['bonus_shields'])),('DEMO SOUNDS',onoff(opts['attract_music'])),
            ('FREEZE',onoff(opts['freeze'])),('COINAGE','FREE PLAY' if opts['free_play'] else opts['coinage']),
            ('COIN A (5)',str(opts['coin_a'])+'X'),('COIN B (6)',str(opts['coin_b'])+'X'),
            ('BONUS COIN ADDER',opts['bonus_coin_adder'].upper()),('SERVICE MODE',onoff(opts['service_mode']))]
