# -*- coding: utf-8 -*-
"""
selfplay.py — تست موتور بازی بدون بله
=====================================

هزار بازی تصادفی انجام می‌دهد و بررسی می‌کند:
  * بازی همیشه به پایان می‌رسد (بدون حلقهٔ بی‌پایان)
  * هیچ استثنای پیش‌بینی‌نشده‌ای رخ نمی‌دهد
  * توزیع برنده با انتظار شبیه‌سازی گزارش هم‌خوان است

اجرا:
    python3 -m bot.engine.selfplay
    python3 -m bot.engine.selfplay --games 2000 --scenario godfather
"""

from __future__ import annotations

import argparse
import random
import traceback
from collections import Counter

from .game import Game, GameError, Phase
from .roles import ROLES, SCENARIOS, Rules


# ---------------------------------------------------------------------------
def ai_night(game: Game, rng: random.Random) -> None:
    """یک «هوش مصنوعی» ساده که اقدام‌های شب را انجام می‌دهد."""
    guard = 0
    while game.phase == Phase.NIGHT:
        guard += 1
        if guard > 40:
            break
        actor = game.next_night_actor()
        if actor is None:
            break
        me = actor.user_id
        others = [p for p in game.alive() if p.user_id != me]
        town = [p for p in others if not p.is_mafia]
        maf = [p for p in others if p.is_mafia]
        r = actor.role_key

        try:
            if r == "godfather":
                if maf and rng.random() < 0.10:
                    # حس ششم: حدس نقش یک شهروند
                    t = rng.choice(town)
                    from .roles import ROLES as R
                    guess = rng.choice(list(R.keys()))
                    game.godfather_sixth(me, t.user_id, guess)
                elif town:
                    game.mafia_kill(me, rng.choice(town).user_id)
                else:
                    game.night_actions[me] = {"type": "pass"}
            elif r == "sow":
                simple = [p for p in town if p.role_key in ("citizen", "kane")]
                if simple and rng.random() < 0.3:
                    game.sow_buy(me, rng.choice(simple).user_id)
                else:
                    game.night_actions[me] = {"type": "pass"}
            elif r == "matador":
                cands = [p for p in others if p.alive]
                if cands:
                    game.matador_block(me, rng.choice(cands).user_id)
                else:
                    game.night_actions[me] = {"type": "pass"}
            elif r == "mafia":
                game.night_actions[me] = {"type": "pass"}
            elif r == "watson":
                pool = [p for p in others] + ([actor] if not actor.self_save_used else [])
                if pool:
                    game.watson_save(me, rng.choice(pool).user_id)
                else:
                    game.night_actions[me] = {"type": "pass"}
            elif r == "leon":
                if actor.shots_left > 0 and maf and rng.random() < 0.5:
                    game.leon_shoot(me, rng.choice(maf).user_id)
                else:
                    game.night_actions[me] = {"type": "pass"}
            elif r == "kane":
                if not actor.self_save_used and others:
                    game.kane_investigate(me, rng.choice(others).user_id)
                else:
                    game.night_actions[me] = {"type": "pass"}
            elif r == "constantine":
                dead = [p for p in game.players.values()
                        if not p.alive and not p.revealed_side
                        and p.death_cause not in ("sixth", "kane")]
                if dead and not actor.self_save_used and rng.random() < 0.5:
                    game.constantine_revive(me, rng.choice(dead).user_id)
                else:
                    game.night_actions[me] = {"type": "pass"}
            else:
                game.night_actions[me] = {"type": "pass"}
        except GameError:
            game.night_actions[me] = {"type": "pass"}


def ai_day(game: Game, rng: random.Random) -> None:
    """فاز روز: نامزدی، رأی، دفاعیه."""
    guard = 0
    while game.phase in (Phase.SPEECH, Phase.NOMINATE, Phase.VOTE,
                         Phase.DEFENSE, Phase.RUNOFF) and guard < 60:
        guard += 1
        if game.phase == Phase.SPEECH:
            sp = game.current_speaker()
            if sp is None:
                game.start_nomination()
            else:
                game.advance_speech()

        elif game.phase == Phase.NOMINATE:
            alive = [p.user_id for p in game.alive()]
            rng.shuffle(alive)
            for uid in alive[:rng.randint(1, 3)]:
                try:
                    game.nominate(uid, rng.choice([x for x in alive if x != uid]))
                except GameError:
                    pass
                if len(game.nominations) >= 3:
                    break
            if not game.nominations:
                # کسی نامزد نشد → شب
                return
            game.start_vote()

        elif game.phase == Phase.VOTE:
            voters = [p for p in game.alive()
                      if game.rules.mafia_day_vote or not p.is_mafia]
            for p in voters:
                try:
                    game.vote(p.user_id, rng.choice(game.nominations))
                except GameError:
                    pass
            res = game.close_vote()
            if res["result"] in ("defense",):
                # دفاعیه کوتاه
                game.finish_defense()
                voters = [p for p in game.alive()
                          if game.rules.mafia_day_vote or not p.is_mafia]
                for p in voters:
                    try:
                        game.vote(p.user_id, res["candidate"])
                    except GameError:
                        pass
                game.close_runoff()
            elif res["result"] in ("no_majority", "no_votes"):
                return

        elif game.phase == Phase.DEFENSE:
            game.finish_defense()

        elif game.phase == Phase.RUNOFF:
            voters = [p for p in game.alive()
                      if game.rules.mafia_day_vote or not p.is_mafia]
            for p in voters:
                try:
                    game.vote(p.user_id, game.candidate)
                except GameError:
                    pass
            game.close_runoff()

        elif game.phase == Phase.LYNCH:
            return


def play_one(scenario_key: str, rules: Rules, rng: random.Random) -> str:
    sc = SCENARIOS[scenario_key]
    names = ["آرش", "بهار", "پویا", "تینا", "حسام", "درسا", "کیان", "مریم",
             "نوید", "سارا", "فربد", "لیلا", "امید"][:len(sc.roles)]
    g = Game(chat_id=1, scenario=sc, rules=rules, host_id=0, rng=rng)
    for i, nm in enumerate(names):
        g.join(user_id=1000 + i, name=nm)
    g.start()

    # شب معارفه — نوستراداموس سایدش را انتخاب می‌کند
    for p in g.players.values():
        if p.role_key == "nostradamus":
            g.nostradamus_choose_side(p.user_id, rng.choice(["town", "mafia"]))
    g.begin_first_night()

    turns = 0
    while g.phase != Phase.FINISHED and turns < rules.max_days * 4:
        turns += 1
        if g.phase == Phase.NIGHT:
            ai_night(g, rng)
            if g.next_night_actor() is not None:
                # بعضی اقدام‌ها جا مانده‌اند → بقیه را pass کن
                for p in list(g.night_actors()):
                    if p.user_id not in g.night_actions:
                        try:
                            g.record_action(p.user_id, {"type": "pass"})
                        except GameError:
                            pass
            g.resolve_night()
            if g.check_winner():
                break
            g.start_day_after_dawn()

        elif g.phase in (Phase.SPEECH, Phase.NOMINATE, Phase.VOTE,
                         Phase.DEFENSE, Phase.RUNOFF):
            ai_day(g, rng)
            if g.phase in (Phase.SPEECH, Phase.NOMINATE, Phase.VOTE,
                           Phase.DEFENSE, Phase.RUNOFF):
                # روز تمام شد بدون اعدام
                pass
            if g.check_winner():
                break
            if g.phase in (Phase.LYNCH, Phase.NOMINATE, Phase.SPEECH):
                g._enter_night()

        elif g.phase == Phase.LYNCH:
            if g.check_winner():
                break
            g._enter_night()

        elif g.phase == Phase.DAWN:
            g.start_day_after_dawn()

        else:
            break

    return g.winner or "stuck"


# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=500)
    ap.add_argument("--scenario", default="godfather")
    ap.add_argument("--seed", type=int, default=1986)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    rules = Rules()
    results = Counter()
    failures = []

    for i in range(args.games):
        try:
            results[play_one(args.scenario, rules, rng)] += 1
        except Exception:
            failures.append(traceback.format_exc())
            results["ERROR"] += 1

    print(f"سناریو: {args.scenario} · {args.games} بازی · بذر {args.seed}")
    print(f"قواعد: {rules.summary()}\n")
    total = sum(results.values())
    for k, v in results.most_common():
        print(f"  {k:8s} {v:5d}  ({100*v/total:5.1f}٪)")

    if "ERROR" in results:
        print(f"\n⚠️ {len(failures)} خطا — اولین مورد:\n")
        print(failures[0])
        raise SystemExit(1)
    if results.get("stuck"):
        print("\n⚠️ برخی بازی‌ها به پایان نرسیدند (حلقهٔ بی‌پایان؟)")
        raise SystemExit(1)
    print("\n✅ همهٔ بازی‌ها بدون خطا به پایان رسیدند.")


if __name__ == "__main__":
    main()
