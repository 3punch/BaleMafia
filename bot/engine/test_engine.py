# -*- coding: utf-8 -*-
"""تست‌های واحد موتور بازی. اجرا: python3 -m bot.engine.test_engine"""
import random
import unittest

from .game import Game, GameError, Phase
from .roles import ROLES, SCENARIOS, Rules, Side


def make_game(n=None, rules=None, rng=None):
    sc = SCENARIOS["godfather"] if n in (None, 11) else SCENARIOS["small"]
    g = Game(1, sc, rules or Rules(), 0, rng or random.Random(1))
    for i in range(len(sc.roles)):
        g.join(1000 + i, f"P{i}")
    return g


class TestLobby(unittest.TestCase):
    def test_capacity(self):
        g = make_game()
        with self.assertRaises(GameError):
            g.join(9999, "اضافه")

    def test_role_distribution(self):
        g = make_game()
        sides = [p.side for p in g.players.values()]
        self.assertEqual(sides.count(Side.MAFIA), 4)
        self.assertEqual(sides.count(Side.NEUTRAL), 1)
        self.assertEqual(sides.count(Side.TOWN), 6)

    def test_all_roles_unique_assignment(self):
        """نقش‌ها باید دقیقاً همان چندگانگی سناریو را داشته باشند."""
        g = make_game()
        got = sorted(p.role_key for p in g.players.values())
        self.assertEqual(got, sorted(SCENARIOS["godfather"].roles))

    def test_join_leave_reseats(self):
        g = Game(1, SCENARIOS["godfather"], Rules(), 0, random.Random(1))
        g.join(1, "الف"); g.join(2, "ب"); g.join(3, "پ")
        g.leave(2)
        self.assertEqual([p.seat for p in g.players.values()], [1, 2])

    def test_cannot_start_early(self):
        g = Game(1, SCENARIOS["godfather"], Rules(), 0, random.Random(1))
        g.join(1, "الف")
        with self.assertRaises(GameError):
            g.start()


class TestNight(unittest.TestCase):
    def setUp(self):
        self.g = make_game(rng=random.Random(42))
        self.g.start()
        self.g._enter_night()   # اقدام‌های شب فقط در فاز NIGHT مجازند

    def test_blocked_player_cannot_act(self):
        g = self.g
        target = next(p for p in g.players.values() if p.role_key == "watson")
        g.blocked.add(target.user_id)
        with self.assertRaises(GameError):
            g.record_action(target.user_id, {"type": "pass"})

    def test_mafia_cannot_kill_teammate(self):
        g = self.g
        gf = next(p for p in g.players.values() if p.role_key == "godfather")
        mate = next(p for p in g.players.values() if p.is_mafia and p is not gf)
        with self.assertRaises(GameError):
            g.mafia_kill(gf.user_id, mate.user_id)

    def test_save_prevents_death(self):
        g = self.g
        gf = next(p for p in g.players.values() if p.role_key == "godfather")
        doc = next(p for p in g.players.values() if p.role_key == "watson")
        victim = next(p for p in g.players.values()
                      if not p.is_mafia and p.user_id not in (doc.user_id,))
        g.night_actions.clear()
        g.mafia_kill(gf.user_id, victim.user_id)
        g.watson_save(doc.user_id, victim.user_id)
        rep = g.resolve_night()
        self.assertTrue(victim.alive, "سیو باید مانع مرگ شود")
        self.assertEqual(rep["deaths"], [])

    def test_matador_blocks_one_night(self):
        g = self.g
        mat = next(p for p in g.players.values() if p.role_key == "matador")
        doc = next(p for p in g.players.values() if p.role_key == "watson")
        g.night_actions.clear()
        g.matador_block(mat.user_id, doc.user_id)
        g.watson_save(doc.user_id, doc.user_id)
        g.resolve_night()
        self.assertTrue(doc.alive)
        self.assertEqual(g.night_actions["_matador_last"], doc.user_id)

    def test_leon_misfire_kills_self(self):
        g = self.g
        leon = next(p for p in g.players.values() if p.role_key == "leon")
        town = next(p for p in g.players.values()
                    if not p.is_mafia and p is not leon)
        g.night_actions.clear()
        g.leon_shoot(leon.user_id, town.user_id)
        g.resolve_night()
        self.assertFalse(leon.alive)
        self.assertTrue(town.alive)

    def test_leon_vest_blocks_first_shot(self):
        """پدرخوانده یک جلیقه دارد: تیر اول لئون اثر نمی‌کند، تیر دوم می‌کشد."""
        g = self.g
        leon = next(p for p in g.players.values() if p.role_key == "leon")
        gf = next(p for p in g.players.values() if p.role_key == "godfather")
        g.night_actions.clear()
        g.leon_shoot(leon.user_id, gf.user_id)
        g.resolve_night()
        self.assertTrue(gf.alive, "جلیقه باید جان پدرخوانده را نجات دهد")
        self.assertEqual(gf.vest, 0, "جلیقه باید مصرف شود")

        g2 = make_game(rng=random.Random(7)); g2.start(); g2._enter_night()
        l2 = next(p for p in g2.players.values() if p.role_key == "leon")
        gf2 = next(p for p in g2.players.values() if p.role_key == "godfather")
        gf2.vest = 0
        g2.night_actions.clear()
        g2.leon_shoot(l2.user_id, gf2.user_id)
        g2.resolve_night()
        self.assertFalse(gf2.alive, "بدون جلیقه، تیر لئون می‌کشد")

    def test_sixth_sense_cannot_be_saved(self):
        g = self.g
        gf = next(p for p in g.players.values() if p.role_key == "godfather")
        doc = next(p for p in g.players.values() if p.role_key == "watson")
        victim = next(p for p in g.players.values()
                      if not p.is_mafia and p.user_id != doc.user_id)
        g.night_actions.clear()
        g.godfather_sixth(gf.user_id, victim.user_id, victim.role_key)
        g.watson_save(doc.user_id, victim.user_id)
        g.resolve_night()
        self.assertFalse(victim.alive, "حس ششم نباید با سیو خنثی شود")

    def test_sixth_sense_wrong_guess(self):
        g = self.g
        gf = next(p for p in g.players.values() if p.role_key == "godfather")
        victim = next(p for p in g.players.values() if not p.is_mafia)
        wrong = "citizen" if victim.role_key != "citizen" else "leon"
        g.night_actions.clear()
        g.godfather_sixth(gf.user_id, victim.user_id, wrong)
        g.resolve_night()
        self.assertTrue(victim.alive)

    def test_sow_buy_converts_to_mafia(self):
        g = self.g
        sow = next(p for p in g.players.values() if p.role_key == "sow")
        simple = next(p for p in g.players.values() if p.role_key == "citizen")
        g.night_actions.clear()
        g.sow_buy(sow.user_id, simple.user_id)
        g.resolve_night()
        self.assertTrue(simple.is_mafia)
        self.assertTrue(simple.bought)          # هدف خریداری شد
        self.assertTrue(sow.used_ability)       # ساول توانش را مصرف کرد

    def test_sow_cannot_buy_special_role(self):
        g = self.g
        sow = next(p for p in g.players.values() if p.role_key == "sow")
        leon = next(p for p in g.players.values() if p.role_key == "leon")
        with self.assertRaises(GameError):
            g.sow_buy(sow.user_id, leon.user_id)

    def test_matador_cannot_repeat_target(self):
        g = self.g
        mat = next(p for p in g.players.values() if p.role_key == "matador")
        victim = next(p for p in g.players.values() if p is not mat)
        g.matador_block(mat.user_id, victim.user_id)
        g.night_actions["_matador_last"] = victim.user_id
        g.night_actions.pop(mat.user_id)
        with self.assertRaises(GameError):
            g.matador_block(mat.user_id, victim.user_id)

    def test_constantine_cannot_revive_revealed(self):
        g = self.g
        con = next(p for p in g.players.values() if p.role_key == "constantine")
        dead = next(p for p in g.players.values() if p.role_key == "citizen")
        dead.alive = False
        dead.revealed_side = "town"
        with self.assertRaises(GameError):
            g.constantine_revive(con.user_id, dead.user_id)

    def test_kane_reveals_and_dies(self):
        g = self.g
        kane = next(p for p in g.players.values() if p.role_key == "kane")
        maf = next(p for p in g.players.values() if p.role_key == "mafia")
        g.night_actions.clear()
        g.kane_investigate(kane.user_id, maf.user_id)
        rep = g.resolve_night()
        self.assertEqual(maf.revealed_side, "mafia")
        self.assertFalse(kane.alive, "هم‌شهری کین باید با تیر غیب حذف شود")


class TestDay(unittest.TestCase):
    def setUp(self):
        self.g = make_game(rng=random.Random(3))
        self.g.start()
        for p in self.g.players.values():
            if p.role_key == "nostradamus":
                self.g.nostradamus_choose_side(p.user_id, "town")
        self.g.begin_first_night()
        self.g._enter_day()
        self.g.start_nomination()

    def test_mafia_cannot_vote_by_default(self):
        g = self.g
        maf = next(p for p in g.players.values() if p.is_mafia)
        town = next(p for p in g.players.values() if not p.is_mafia)
        g.nominate(town.user_id, maf.user_id)
        g.start_vote()
        with self.assertRaises(GameError):
            g.vote(maf.user_id, maf.user_id)

    def test_mafia_can_vote_when_allowed(self):
        g = make_game(rules=Rules(mafia_day_vote=True), rng=random.Random(3))
        g.start()
        for p in g.players.values():
            if p.role_key == "nostradamus":
                g.nostradamus_choose_side(p.user_id, "town")
        g.begin_first_night(); g._enter_day(); g.start_nomination()
        maf = next(p for p in g.players.values() if p.is_mafia)
        town = next(p for p in g.players.values() if not p.is_mafia)
        g.nominate(town.user_id, maf.user_id)
        g.start_vote()
        g.vote(maf.user_id, maf.user_id)   # مجاز
        self.assertEqual(len(g.votes), 1)

    def test_max_three_nominations(self):
        g = self.g
        alive = g.alive_ids()
        for i in range(3):
            g.nominate(alive[0], alive[i + 1])
        with self.assertRaises(GameError):
            g.nominate(alive[1], alive[5])

    def test_cannot_nominate_self(self):
        g = self.g
        a = g.alive_ids()[0]
        with self.assertRaises(GameError):
            g.nominate(a, a)

    def test_no_majority_means_no_lynch(self):
        g = make_game(rules=Rules(lynch_threshold="majority"),
                      rng=random.Random(3))
        g.start()
        for p in g.players.values():
            if p.role_key == "nostradamus":
                g.nostradamus_choose_side(p.user_id, "town")
        g.begin_first_night(); g._enter_day(); g.start_nomination()
        ids = g.alive_ids()
        g.nominate(ids[0], ids[1])
        g.start_vote()
        town_voter = next(p for p in g.alive() if not p.is_mafia)
        g.vote(town_voter.user_id, ids[1])   # فقط یک رأی از ۱۰ واجد
        res = g.close_vote()
        self.assertIn(res["result"], ("no_majority", "defense"))
        if res["result"] == "no_majority":
            self.assertIsNone(g.last_lynched)

    def test_tie_rule_last_wins(self):
        g = self.g
        ids = g.alive_ids()
        g.nominate(ids[0], ids[1])
        g.nominate(ids[2], ids[3])
        g.start_vote()
        voters = [p for p in g.alive() if not p.is_mafia][:4]
        g.vote(voters[0].user_id, ids[1])
        g.vote(voters[1].user_id, ids[1])
        g.vote(voters[2].user_id, ids[3])
        g.vote(voters[3].user_id, ids[3])
        res = g.close_vote()
        if res["result"] == "lynched":
            self.assertEqual(res["target"], ids[3], "قاعدهٔ last: نامزد بعدی می‌برد")

    def test_lynch_kills_and_reveals(self):
        g = self.g
        ids = g.alive_ids()
        victim = ids[1]
        g.nominate(ids[0], victim)
        g.start_vote()
        for p in g.alive():
            if not p.is_mafia:
                g.vote(p.user_id, victim)
        res = g.close_vote()
        if res["result"] == "defense":
            g.finish_defense()
            for p in g.alive():
                if not p.is_mafia:
                    g.vote(p.user_id, victim)
            res = g.close_runoff()
        self.assertEqual(res["result"], "lynched")
        self.assertFalse(g.players[victim].alive)
        self.assertIsNotNone(g.players[victim].revealed_side)

    def test_dead_player_cannot_vote(self):
        g = self.g
        ids = g.alive_ids()
        dead = g.players[ids[1]]
        dead.alive = False
        g.nominate(ids[0], ids[2])
        g.start_vote()
        with self.assertRaises(GameError):
            g.vote(dead.user_id, ids[2])


class TestWin(unittest.TestCase):
    def test_town_wins_when_all_mafia_dead(self):
        g = make_game(rng=random.Random(9))
        g.start()
        for p in g.players.values():
            if p.role_key == "nostradamus":
                g.nostradamus_choose_side(p.user_id, "town")
        for p in g.players.values():
            if p.is_mafia:
                p.alive = False
        self.assertEqual(g.check_winner(), "town")

    def test_mafia_wins_at_parity(self):
        g = make_game(rng=random.Random(9))
        g.start()
        for p in g.players.values():
            if p.role_key == "nostradamus":
                g.nostradamus_choose_side(p.user_id, "town")
        town = [p for p in g.players.values() if not p.is_mafia]
        # مافیا ۴ نفر → شهر را به ۴ نفر برسانیم
        for p in town[4:]:
            p.alive = False
        self.assertEqual(g.check_winner(), "mafia")

    def test_nostradamus_on_mafia_side_does_not_count_for_town(self):
        g = make_game(rng=random.Random(9))
        g.start()
        nost = next(p for p in g.players.values() if p.role_key == "nostradamus")
        nost.nost_side = "mafia"          # اگر مستقل با مافیا باشد، شهر حساب نمی‌شود
        town = [p for p in g.players.values()
                if not p.is_mafia and p.role_key != "nostradamus"]
        for p in town[3:]:
            p.alive = False               # ۳ شهروند + ۴ مافیا → مافیا برنده
        self.assertEqual(g.check_winner(), "mafia")


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestIdTypes(unittest.TestCase):
    """رگرسیون: بله شناسهٔ کاربر را رشته می‌فرستد؛ نباید دو صندلی بگیرد."""

    def test_string_id_joins_once(self):
        g = make_game()
        g.players.clear()          # لابی تازه
        g.join("500", "الف")
        self.assertEqual(len(g.players), 1)
        self.assertIn(500, g.players)      # کلید همیشه int است
        with self.assertRaises(GameError):  # همان نفر با نوع دیگر
            g.join(500, "الف")

    def test_string_id_can_vote(self):
        g = make_game()
        g.start(); g._enter_day(); g.start_nomination()
        a = next(p for p in g.alive() if not p.is_mafia)   # مافیا رأی ندارد
        b = next(p for p in g.alive() if p.user_id != a.user_id)
        g.nominate(a.user_id, b.user_id)
        g.start_vote()
        g.vote(str(a.user_id), b.user_id)   # شناسهٔ رشته‌ای از سمت بله
        self.assertEqual(g.vote_tally()[b.user_id], 1)


class TestNightDeadlock(unittest.TestCase):
    """رگرسیون: نقشِ بدون توان نباید فاز شب را قفل کند."""

    def _drain(self, g):
        """همهٔ بازیگران شب را رد کن؛ اگر کسی بی‌نهایت برگردد، None نمی‌شود."""
        for _ in range(50):
            a = g.next_night_actor()
            if a is None:
                return True
            g.night_actions[a.user_id] = {"type": "pass"}
        return False

    def test_leon_without_shots_skipped(self):
        g = make_game(); g.start(); g._enter_night()
        leon = next(p for p in g.players.values() if p.role_key == "leon")
        leon.shots_left = 0
        self.assertTrue(self._drain(g))

    def test_sow_after_buying_skipped(self):
        g = make_game(); g.start(); g._enter_night()
        sow = next(p for p in g.players.values() if p.role_key == "sow")
        sow.used_ability = True
        self.assertTrue(self._drain(g))

    def test_kane_after_investigating_skipped(self):
        g = make_game(); g.start(); g._enter_night()
        kane = next(p for p in g.players.values() if p.role_key == "kane")
        kane.self_save_used = True     # قابلیتش سوخته
        self.assertTrue(self._drain(g))

    def test_constantine_after_revive_skipped(self):
        g = make_game(); g.start(); g._enter_night()
        c = next(p for p in g.players.values() if p.role_key == "constantine")
        c.self_save_used = True
        self.assertTrue(self._drain(g))

    def test_leon_misfire_kills_the_actual_shooter(self):
        """رگرسیون: وقتی اقدام‌های دیگری هم در شب ثبت شده، لئون باید خودش بمیرد."""
        g = make_game(); g.start(); g._enter_night()
        leon = next(p for p in g.players.values() if p.role_key == "leon")
        doctor = next(p for p in g.players.values() if p.role_key == "watson")
        citizen = next(p for p in g.players.values() if p.role_key == "citizen")
        g.night_actions.clear()
        g.leon_shoot(leon.user_id, citizen.user_id)     # اشتباه: شهروند
        g.watson_save(doctor.user_id, doctor.user_id)   # اقدام اضافی برای تغییر ترتیب dict
        g.resolve_night()
        self.assertFalse(leon.alive)
        self.assertTrue(citizen.alive)
        self.assertTrue(doctor.alive)
