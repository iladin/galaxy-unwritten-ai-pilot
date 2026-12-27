"""How fast and how right is a model? python bench.py models\\*.gguf [--threads 6] [--show]"""
import argparse, glob, statistics, time
from brain import Brain
from orders import understand

STATUS = {"ships": ["Lancer", "Kestrel"], "enemies": ["RJK Kestrel 43838", "RJK Reaper 43840"],
          "stations": ["Tyudun Rest Outpost", "Tyudun Rest Controller Fab"]}
A, L, K = "all", "Lancer", "Kestrel"
E1, E2 = STATUS["enemies"]
OUT, FAB = STATUS["stations"]
NEAR = "nearest enemy"


def any_enemy(ship):
    return [{(ship, "attack", t)} for t in (NEAR, E1, E2)] + [{(ship, "clear")}]


# (what the player says, every set of orders that is right). Targets count only for attack, dock and protect.
CASES = [
    ("RED, follow me", [{(A, "follow")}]),
    ("stick with me", [{(A, "follow")}]),
    ("everyone on me, we're leaving", [{(A, "follow")}]),
    ("Kestrel, come with me", [{(K, "follow")}]),
    ("protect me", [{(A, "protect", "player")}]),
    ("I'm taking fire, help!", [{(A, "protect", "player")}, {(A, "clear")}, {(A, "attack", NEAR)}]),
    ("watch my back", [{(A, "protect", "player")}]),
    ("Lancer, guard Kestrel", [{(L, "protect", K)}]),
    ("Kestrel, escort me", [{(K, "protect", "player")}, {(K, "follow")}]),
    ("attack my target", any_enemy(A)),
    ("kill the Reaper", [{(A, "attack", E2)}]),
    ("Lancer, engage the enemy Kestrel", [{(L, "attack", E1)}]),
    ("weapons free, take them all out", [{(A, "clear")}]),
    ("wipe out these pirates", [{(A, "clear")}]),
    ("Kestrel, go get him", any_enemy(K)),
    ("hold your position", [{(A, "hold")}]),
    ("stop", [{(A, "hold")}]),
    ("wait here until I get back", [{(A, "hold")}]),
    ("Lancer, stay put", [{(L, "hold")}]),
    ("cease fire", [{(A, "hold")}]),
    ("go back to the base", [{(A, "retreat")}, {(A, "dock", OUT)}, {(A, "dock", "nearest station")}]),
    ("get out of there, now!", [{(A, "retreat")}]),
    ("Lancer, you're hurt, fall back", [{(L, "retreat")}]),
    ("dock at the outpost", [{(A, "dock", OUT)}]),
    ("Kestrel, land at the controller fab", [{(K, "dock", FAB)}]),
    ("dock somewhere close", [{(A, "dock", "nearest station")}, {(A, "dock", OUT)}, {(A, "dock", FAB)}]),
    ("get yourselves fixed up", [{(A, "repair")}]),
    ("Lancer, go repair your hull", [{(L, "repair")}]),
    ("rearm your missiles", [{(A, "rearm")}]),
    ("Lancer, restock on missiles", [{(L, "rearm")}]),
    ("patrol the area", [{(A, "patrol")}]),
    ("Kestrel, keep an eye on this sector", [{(K, "patrol")}]),
    ("grab that loot", [{(A, "collect")}]),
    ("Kestrel, scoop up those containers", [{(K, "collect")}]),
    ("start mining", [{(A, "mine")}]),
    ("go make us some money trading", [{(A, "trade")}]),
    ("carry on with what you were doing", [{(A, "resume")}]),
    ("Lancer protect me, Kestrel attack the Reaper", [{(L, "protect", "player"), (K, "attack", E2)}]),
    ("Kestrel hold here, Lancer follow me", [{(K, "hold"), (L, "follow")}]),
    ("Lancer go home and Kestrel stay with me", [{(L, "retreat"), (K, "follow")}, {(L, "dock", OUT), (K, "follow")},
                                               {(L, "retreat"), (K, "protect", "player")}, {(L, "dock", "nearest station"), (K, "follow")}]),
    ("how's your shield?", [set()]),
    ("are there any enemies around?", [set()]),
    ("good job back there", [set()]),
    ("hello, can you hear me?", [set()]),
    ("what do you think of this place?", [set()]),
    ("sell my ship", [set()]),
    ("tell me a joke", [set()]),
    ("don't do anything yet", [set(), {(A, "hold")}]),
]


# A second set. Its failures were used to improve the prompt too.
MORE = [
    ("tag along with me", [{(A, "follow")}]),
    ("RED, come back here", [{(A, "follow")}]),
    ("Lancer, keep close to me", [{(L, "follow")}]),
    ("don't let them hurt me", [{(A, "protect", "player")}]),
    ("I need cover over here", [{(A, "protect", "player")}]),
    ("shield me while I dock", [{(A, "protect", "player")}]),
    ("Kestrel, look after Lancer", [{(K, "protect", L)}]),
    ("somebody get this guy off my tail", [{(A, "protect", "player")}] + any_enemy(A)),
    ("blow up that Reaper", [{(A, "attack", E2)}]),
    ("Lancer, light him up", any_enemy(L)),
    ("open fire on the closest one", any_enemy(A)),
    ("leave none of them alive", [{(A, "clear")}]),
    ("get rid of all those raiders", [{(A, "clear")}]),
    ("halt", [{(A, "hold")}]),
    ("Kestrel, don't move", [{(K, "hold")}]),
    ("break off the attack", [{(A, "hold")}, {(A, "retreat")}]),
    ("stay here and wait for me", [{(A, "hold")}]),
    ("we can't win this, pull out", [{(A, "retreat")}]),
    ("Kestrel, head home", [{(K, "retreat")}, {(K, "dock", OUT)}, {(K, "dock", "nearest station")}]),
    ("save yourself, Lancer", [{(L, "retreat")}]),
    ("park at the nearest station", [{(A, "dock", "nearest station")}, {(A, "dock", OUT)}]),
    ("Lancer, dock at Tyudun Rest Outpost", [{(L, "dock", OUT)}]),
    ("you look banged up, get that hull sorted", [{(A, "repair")}]),
    ("Kestrel, see a mechanic", [{(K, "repair")}]),
    ("go stock up on ammo", [{(A, "rearm")}]),
    ("Kestrel, you need more flares", [{(K, "rearm")}]),
    ("fly around and look for hostiles", [{(A, "patrol")}]),
    ("guard this sector", [{(A, "patrol")}]),
    ("there's cargo floating out there, get it", [{(A, "collect")}]),
    ("Lancer, salvage those crates", [{(L, "collect")}]),
    ("harvest some asteroids", [{(A, "mine")}]),
    ("go earn some credits hauling goods", [{(A, "trade")}]),
    ("continue your previous task", [{(A, "resume")}]),
    ("Kestrel follow me and Lancer dock at the outpost", [{(K, "follow"), (L, "dock", OUT)}]),
    ("Lancer, hold. Kestrel, kill the Reaper", [{(L, "hold"), (K, "attack", E2)}]),
    ("Kestrel, get repaired, then Lancer, cover me", [{(K, "repair"), (L, "protect", "player")}]),
    ("what's your status?", [set()]),
    ("thanks, buddy", [set()]),
    ("who are you?", [set()]),
    ("how much hull have you got left?", [set()]),
    ("which enemy is closest?", [set()]),
    ("make me a sandwich", [set()]),
    ("declare war on Helion", [set()]),
    ("that was close", [set()]),
]


# Written after the last change to the prompt and never used to improve it: the honest score.
FRESH = [
    ("fall in behind me", [{(A, "follow")}]),
    ("Lancer, join me", [{(L, "follow")}]),
    ("let's go, keep up", [{(A, "follow")}]),
    ("they're all over me, I need support", [{(A, "protect", "player")}, {(A, "clear")}]),
    ("Kestrel, be my bodyguard", [{(K, "protect", "player")}]),
    ("make sure nothing happens to Kestrel, Lancer", [{(L, "protect", K)}]),
    ("defend my ship", [{(A, "protect", "player")}]),
    ("shoot down the Reaper", [{(A, "attack", E2)}]),
    ("Kestrel, destroy that guy", any_enemy(K)),
    ("focus your fire on 43838", [{(A, "attack", E1)}]),
    ("sink that ship", any_enemy(A)),
    ("eliminate every hostile", [{(A, "clear")}]),
    ("finish them all", [{(A, "clear")}]),
    ("stay right there", [{(A, "hold")}]),
    ("Lancer, full stop", [{(L, "hold")}]),
    ("stop shooting", [{(A, "hold")}]),
    ("abort, abort, get clear of here", [{(A, "retreat")}]),
    ("Lancer, disengage and head for safety", [{(L, "retreat")}]),
    ("return to base", [{(A, "retreat")}, {(A, "dock", OUT)}, {(A, "dock", "nearest station")}]),
    ("take a berth at the outpost", [{(A, "dock", OUT)}]),
    ("Kestrel, go to the controller fab and dock", [{(K, "dock", FAB)}]),
    ("fix your ship", [{(A, "repair")}]),
    ("Kestrel, your hull is a mess, take care of it", [{(K, "repair")}]),
    ("reload your torpedoes", [{(A, "rearm")}]),
    ("Lancer, go buy some missiles", [{(L, "rearm")}]),
    ("do some rounds in this sector", [{(A, "patrol")}]),
    ("Lancer, scout around for pirates", [{(L, "patrol")}]),
    ("gather up the wreckage", [{(A, "collect")}]),
    ("Kestrel, fetch that container", [{(K, "collect")}]),
    ("we need ore, get digging", [{(A, "mine")}]),
    ("do some trading", [{(A, "trade")}]),
    ("as you were", [{(A, "resume")}]),
    ("Kestrel shoot the Reaper, Lancer stay with me", [{(K, "attack", E2), (L, "follow")}, {(K, "attack", E2), (L, "protect", "player")}]),
    ("Lancer, repair. Kestrel, patrol the sector", [{(L, "repair"), (K, "patrol")}]),
    ("everything okay over there?", [set()]),
    ("how many enemies do you see?", [set()]),
    ("you're the best", [set()]),
    ("where are we?", [set()]),
    ("sing me a song", [set()]),
    ("give me a million credits", [set()]),
]


def plain(orders):
    """Orders as a set to compare: both ships doing one thing is the same as 'all'."""
    out = set()
    for o in orders:
        ship, do, target = o
        if do in ("talk", "refuse"):
            continue
        out.add((ship, do, target) if do in ("attack", "dock", "protect") else (ship, do))
    for t in list(out):
        if {(L, *t[1:]), (K, *t[1:])} <= out:
            out = (out - {(L, *t[1:]), (K, *t[1:])}) | {(A, *t[1:])}
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("models", nargs="+")
    p.add_argument("--threads", type=int, default=6)
    p.add_argument("--show", action="store_true", help="print the wrong answers")
    p.add_argument("--tuning", action="store_true", help="the phrases the prompt was tuned with, instead of the fresh ones")
    args = p.parse_args()
    for path in [f for m in args.models for f in sorted(glob.glob(m))]:
        start = time.perf_counter()
        brain = Brain(path, args.threads)
        try:
            brain.pick("radio check")  # reads the fixed part of the prompt once
            ready, times, right = time.perf_counter() - start, [], 0
            for text, good in (CASES + MORE if args.tuning else FRESH):
                t = time.perf_counter()
                got = understand(text, STATUS, brain.pick, brain.name)
                times.append(time.perf_counter() - t)
                ok = plain(got) in good
                right += ok
                if args.show and not ok:
                    print(f"  x {text!r}: {sorted(plain(got))}")
            times.sort()
            print(f"{brain.model}: {right}/{len(times)} right, median {statistics.median(times):.2f} s, "
                  f"slowest {times[-1]:.2f} s, ready in {ready:.1f} s, {args.threads} threads", flush=True)
        finally:
            brain.close()


if __name__ == "__main__":
    main()
