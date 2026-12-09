# -*- coding: utf-8 -*-
"""
game.py — موتور بازی مافیا (مستقل از بله)
=========================================

این فایل هیچ ارتباطی با API ندارد؛ فقط وضعیت و قواعد بازی را نگه می‌دارد.
به همین دلیل می‌توان کل بازی را بدون تلگرام/بله و با یک اسکریپت تست کرد
(`python3 -m bot.engine.selfplay`).

چرخهٔ یک روز
------------
    NIGHT  →  DAWN (نتایج شب)  →  SPEECH (نوبت‌های صحبت)
           →  NOMINATE (معرفی نامزدها)  →  VOTE  →  DEFENSE  →  RUNOFF
           →  LYNCH (نتیجه)  →  NIGHT ...

قواعد کلیدی که از شبیه‌سازی گزارش (بخش ۸) آمده‌اند:
  * `mafia_day_vote=False` — رأی مافیا در روز برد شهر را از ۱۳٪ به ۰٫۲٪ می‌برد.
  * `lynch_threshold="plurality"` — اکثریت مطلق شهر را فلج می‌کند.
  * `start_night=False` — شروع با شب شانس شهر را تقریباً نصف می‌کند.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from .roles import ROLES, Rules, Scenario, Side


# ---------------------------------------------------------------------------
class Phase(str, Enum):
    LOBBY = "lobby"
    INTRO = "intro"          # شب معارفه (آشنایی مافیا + نوستراداموس)
    NIGHT = "night"
    DAWN = "dawn"
    SPEECH = "speech"
    NOMINATE = "nominate"
    VOTE = "vote"
    DEFENSE = "defense"
    RUNOFF = "runoff"
    LYNCH = "lynch"
    FINISHED = "finished"


DAY_PHASES = {Phase.SPEECH, Phase.NOMINATE, Phase.VOTE,
              Phase.DEFENSE, Phase.RUNOFF, Phase.LYNCH}


# ---------------------------------------------------------------------------
@dataclass
class Player:
    user_id: int
    name: str
    role_key: str
    alive: bool = True
    seat: int = 0
    # وضعیت‌های نقش
    vest: int = 0                 # جلیقه (پدرخوانده / لئون)
    self_save_used: bool = False  # دکتر
    shots_left: int = 0           # لئون
    bought: bool = False          # شهروندِ خریداری‌شده
    used_ability: bool = False    # ساول: خرید انجام شد / کنستانتین: احضار شد
    revealed_side: Optional[str] = None
    skip_next_night: bool = False  # اثر ماتادور
    death_cause: str = ""
    # نوستراداموس
    nost_side: Optional[str] = None

    @property
    def role(self):
        return ROLES[self.role_key]

    @property
    def side(self) -> Side:
        return self.role.side

    @property
    def is_mafia(self) -> bool:
        return self.role.side == Side.MAFIA

    def display(self) -> str:
        return f"{self.name} (#{self.seat})"


@dataclass
class Vote:
    voter: int
    target: int


# ---------------------------------------------------------------------------
class GameError(Exception):
    """خطای قابل نمایش به کاربر (مثلاً «نوبت شما نیست»)."""


class Game:
    def __init__(self, chat_id: int, scenario: Scenario, rules: Rules,
                 host_id: int, rng: Optional[random.Random] = None):
        self.chat_id = chat_id
        self.scenario = scenario
        self.rules = rules
        self.host_id = host_id
        self.rng = rng or random.Random()
        self.players: dict[int, Player] = {}
        self.phase = Phase.LOBBY
        self.day = 0
        self.log: list[str] = []
        self.winner: Optional[str] = None
        self.draw_reason: str = ""

        # فاز شب — اقدام‌های ثبت‌شده
        self.night_actions: dict[str, object] = {}
        self.blocked: set[int] = set()

        # فاز روز
        self.speech_order: list[int] = []
        self.speech_index = 0
        self.challenge_used: list[int] = []
        self.nominations: list[int] = []
        self.votes: list[Vote] = []
        self.vote_round = 1
        self.candidate: Optional[int] = None
        self.last_lynched: Optional[int] = None

        # مافیا
        self.mafia_ids: set[int] = set()
        self.dead: list[Player] = []

        # لاگ عمومی رویدادها برای «یادآوری» به بازیکن
        self.public_deaths: list[str] = []

    # ------------------------------------------------------------------
    # مدیریت بازیکنان
    # ------------------------------------------------------------------
    @property
    def max_players(self) -> int:
        return len(self.scenario.roles)

    def join(self, user_id: int, name: str) -> None:
        # بله گاهی شناسه را رشته می‌فرستد؛ همه‌جا int نگه می‌داریم
        user_id = int(user_id)
        if self.phase != Phase.LOBBY:
            raise GameError("ثبت‌نام این بازی بسته شده است.")
        if user_id in self.players:
            raise GameError("شما قبلاً ثبت‌نام کرده‌اید.")
        if len(self.players) >= self.max_players:
            raise GameError("ظرفیت بازی پر است.")

        # نقش‌ها به‌صورت تصادفی از «استخر باقی‌مانده» تخصیص داده می‌شوند
        # (چندگانگی حفظ می‌شود: مثلاً دو شهروند ساده دو اسلات جدا دارند)
        taken = [p.role_key for p in self.players.values()]
        pool = list(self.scenario.roles)
        for k in taken:
            if k in pool:
                pool.remove(k)
        if not pool:
            raise GameError("ظرفیت بازی پر است.")
        role_key = self.rng.choice(pool)

        p = Player(user_id=user_id, name=name, role_key=role_key,
                   seat=len(self.players) + 1)
        self._init_role_state(p)
        self.players[user_id] = p

    def leave(self, user_id: int) -> bool:
        user_id = int(user_id)
        if self.phase != Phase.LOBBY or user_id not in self.players:
            return False
        del self.players[user_id]
        for i, p in enumerate(self.players.values(), start=1):
            p.seat = i
        return True

    def _init_role_state(self, p: Player) -> None:
        r = p.role_key
        if r == "godfather":
            p.vest = 1
        elif r == "leon":
            p.shots_left = 2
            p.vest = 1

    # ------------------------------------------------------------------
    # شروع
    # ------------------------------------------------------------------
    def start(self) -> None:
        if self.phase != Phase.LOBBY:
            raise GameError("بازی قبلاً شروع شده است.")
        if len(self.players) < self.max_players:
            raise GameError(
                f"برای این سناریو به {self.max_players} بازیکن نیاز است "
                f"(الان {len(self.players)} نفر)."
            )
        self.mafia_ids = {uid for uid, p in self.players.items() if p.is_mafia}
        self.day = 0
        self.phase = Phase.INTRO
        self.log.append("بازی شروع شد — شب معارفه.")

    def begin_first_night(self) -> None:
        """پایان شب معارفه: یا مستقیم به شب می‌رویم یا به روز اول."""
        if self.rules.start_night:
            self._enter_night()
        else:
            self.day = 1
            self._enter_day()

    # ------------------------------------------------------------------
    # شب
    # ------------------------------------------------------------------
    def _enter_night(self) -> None:
        self.day += 1
        self.phase = Phase.NIGHT
        self.night_actions = {}
        self.blocked = set()
        for p in self.players.values():
            p.skip_next_night = False

    def alive(self) -> list[Player]:
        return [p for p in self.players.values() if p.alive]

    def alive_ids(self) -> list[int]:
        return [p.user_id for p in self.alive()]

    def get(self, user_id: int) -> Player:
        user_id = int(user_id)
        if user_id not in self.players:
            raise GameError("شما در این بازی نیستید.")
        return self.players[user_id]

    def alive_player(self, user_id: int) -> Player:
        p = self.get(user_id)
        if not p.alive:
            raise GameError("شما از بازی خارج شده‌اید.")
        return p

    def require_phase(self, *phases: Phase) -> None:
        if self.phase not in phases:
            raise GameError("الان زمان این کار نیست.")

    # ---------------------------- اقدام‌های شب ----------------------------
    def night_actors(self) -> list[Player]:
        """نقش‌هایی که باید شب بیدار شوند (به ترتیب)."""
        order = []
        for p in self.alive():
            r = p.role_key
            if r in ("godfather", "sow", "matador", "mafia", "watson",
                     "leon", "kane", "constantine"):
                order.append(p)
        order.sort(key=lambda p: (p.role.night_order, p.seat))
        return order

    def next_night_actor(self) -> Optional[Player]:
        """
        بازیگر بعدی شب.

        نکته: نقش‌هایی که توانشان تمام شده نباید دوباره نوبت بگیرند،
        وگرنه بازی برای همیشه در فاز شب می‌ماند (لئون بعد از دو شلیک).
        """
        for p in self.night_actors():
            if p.user_id in self.night_actions or p.user_id in self.blocked:
                continue
            if not self.has_night_ability(p):
                continue
            return p
        return None

    def has_night_ability(self, p: Player) -> bool:
        """آیا این نقش هنوز توان شبانهٔ قابل استفاده دارد؟"""
        r = p.role_key
        if r == "leon":
            return p.shots_left > 0
        if r == "sow":
            return not p.used_ability
        if r == "kane":
            return not p.self_save_used
        if r == "constantine":
            return not p.self_save_used
        if r == "matador":
            return True          # هر شب، مگر هدف تکراری
        return True

    def is_blocked(self, user_id: int) -> bool:
        return user_id in self.blocked

    def record_action(self, user_id: int, action: dict) -> None:
        self.require_phase(Phase.NIGHT)
        p = self.alive_player(user_id)
        if self.is_blocked(user_id):
            raise GameError("توانایی شما امشب توسط ماتادور گرفته شده است.")
        if user_id in self.night_actions:
            raise GameError("شما امشب اقدام خود را انجام داده‌اید.")
        self.night_actions[user_id] = action

    # ---------- اقدام‌های مشخص ----------
    def mafia_kill(self, godfather_id: int, target_id: int) -> None:
        """شلیک شب مافیا (تصمیم پدرخوانده)."""
        self.require_phase(Phase.NIGHT)
        gf = self.alive_player(godfather_id)
        if gf.role_key not in ("godfather", "mafia"):
            raise GameError("فقط تیم مافیا می‌تواند شلیک کند.")
        t = self.get(target_id)
        if not t.alive:
            raise GameError("این بازیکن زنده نیست.")
        if t.is_mafia:
            raise GameError("نمی‌توانید به هم‌تیمی خود شلیک کنید.")
        self.night_actions[godfather_id] = {"type": "kill", "target": target_id}

    def godfather_sixth(self, godfather_id: int, target_id: int, role_guess: str) -> None:
        """حس ششم پدرخوانده: به‌جای شلیک، نقش یک بازیکن را حدس می‌زند."""
        self.require_phase(Phase.NIGHT)
        gf = self.alive_player(godfather_id)
        if gf.role_key != "godfather":
            raise GameError("فقط پدرخوانده حس ششم دارد.")
        if role_guess not in ROLES:
            raise GameError("نقش نامعتبر.")
        self.night_actions[godfather_id] = {
            "type": "sixth", "target": target_id, "guess": role_guess,
        }

    def sow_buy(self, sow_id: int, target_id: int) -> None:
        self.require_phase(Phase.NIGHT)
        s = self.alive_player(sow_id)
        if s.role_key != "sow":
            raise GameError("فقط ساول گودمن می‌تواند بخرد.")
        if s.used_ability:
            raise GameError("ساول گودمن یک‌بار بیشتر نمی‌تواند بخرد.")
        t = self.get(target_id)
        if not t.alive or t.is_mafia:
            raise GameError("هدف باید یک شهروند زنده باشد.")
        if t.role_key not in ("citizen", "kane", "nostradamus"):
            raise GameError("فقط شهروند ساده (یا هم‌شهری کین) قابل خرید است.")
        self.night_actions[sow_id] = {"type": "buy", "target": target_id}

    def matador_block(self, matador_id: int, target_id: int) -> None:
        self.require_phase(Phase.NIGHT)
        m = self.alive_player(matador_id)
        if m.role_key != "matador":
            raise GameError("فقط ماتادور می‌تواند بلاک کند.")
        t = self.get(target_id)
        if not t.alive:
            raise GameError("هدف زنده نیست.")
        last = self.night_actions.get("_matador_last")
        if last == target_id:
            raise GameError("دو شب متوالی نمی‌توانید یک نفر را نشان دهید.")
        self.night_actions[matador_id] = {"type": "block", "target": target_id}

    def watson_save(self, doctor_id: int, target_id: int) -> None:
        self.require_phase(Phase.NIGHT)
        d = self.alive_player(doctor_id)
        if d.role_key != "watson":
            raise GameError("فقط دکتر واتسون می‌تواند سیو کند.")
        t = self.get(target_id)
        if not t.alive:
            raise GameError("هدف زنده نیست.")
        if target_id == doctor_id and d.self_save_used:
            raise GameError("شما قبلاً از سیو خودتان استفاده کرده‌اید.")
        self.night_actions[doctor_id] = {"type": "save", "target": target_id}

    def leon_shoot(self, leon_id: int, target_id: int) -> None:
        self.require_phase(Phase.NIGHT)
        l = self.alive_player(leon_id)
        if l.role_key != "leon":
            raise GameError("فقط لئون می‌تواند شلیک کند.")
        if l.shots_left <= 0:
            raise GameError("تیر شما تمام شده است.")
        t = self.get(target_id)
        if not t.alive:
            raise GameError("هدف زنده نیست.")
        self.night_actions[leon_id] = {"type": "shoot", "target": target_id}

    def kane_investigate(self, kane_id: int, target_id: int) -> None:
        self.require_phase(Phase.NIGHT)
        k = self.alive_player(kane_id)
        if k.role_key != "kane":
            raise GameError("فقط هم‌شهری کین می‌تواند استعلام بگیرد.")
        if k.self_save_used:  # دوباره‌استفاده = قابلیت سوخته
            raise GameError("قابلیت شما سوخته است.")
        t = self.get(target_id)
        if not t.alive or target_id == kane_id:
            raise GameError("هدف نامعتبر.")
        self.night_actions[kane_id] = {"type": "investigate", "target": target_id}

    def constantine_revive(self, cid: int, target_id: int) -> None:
        self.require_phase(Phase.NIGHT)
        c = self.alive_player(cid)
        if c.role_key != "constantine":
            raise GameError("فقط کنستانتین می‌تواند بازگرداند.")
        if c.self_save_used:
            raise GameError("کنستانتین یک‌بار بیشتر نمی‌تواند احضار کند.")
        t = self.get(target_id)
        if t.alive:
            raise GameError("این بازیکن هنوز زنده است.")
        if t.revealed_side or t.death_cause in ("sixth", "kane"):
            raise GameError("این بازیکن قابل بازگشت نیست (نقشش افشا شده یا سلاخی شده).")
        self.night_actions[cid] = {"type": "revive", "target": target_id}

    def nostradamus_pick(self, nid: int, ids: list[int]) -> dict:
        """شب معارفه: سه نفر انتخاب می‌شوند و تعداد مافیا در آن‌ها اعلام می‌شود."""
        n = self.get(nid)
        if n.role_key != "nostradamus":
            raise GameError("این اقدام مخصوص نوستراداموس است.")
        maf_count = sum(1 for i in ids if self.players[i].is_mafia)
        return {"picks": ids, "mafia_in_picks": maf_count}

    def nostradamus_choose_side(self, nid: int, side: str) -> None:
        n = self.get(nid)
        if n.role_key != "nostradamus":
            raise GameError("این اقدام مخصوص نوستراداموس است.")
        if side not in ("town", "mafia"):
            raise GameError("ساید نامعتبر.")
        n.nost_side = side

    # ------------------------------------------------------------------
    # حل شب  →  سپیده
    # ------------------------------------------------------------------
    def resolve_night(self) -> dict:
        """
        همهٔ اقدام‌های شب را حل می‌کند و گزارش صبح را برمی‌گرداند.
        ترتیب اثر: بلاک → خرید → سیو → شلیک/حس ششم/تیر لئون.
        """
        self.require_phase(Phase.NIGHT)
        report = {"deaths": [], "revived": [], "messages": []}
        acts = dict(self.night_actions)

        # ۱) بلاک ماتادور — اقدام هدف را بی‌اثر می‌کند
        block_target = None
        for _uid, a in acts.items():
            if isinstance(a, dict) and a.get("type") == "block":
                block_target = a["target"]
        if block_target is not None:
            # اقدام هدفِ ماتادور در این شب بی‌اثر می‌شود
            acts = {k: v for k, v in acts.items() if k != block_target}
            self.blocked.add(block_target)
        # ماتادور دو شب متوالی یک نفر را نشان نمی‌دهد
        self.night_actions["_matador_last"] = block_target

        # ۲) خرید ساول گودمن
        sow_id: Optional[int] = None
        sow_buy_target: Optional[int] = None
        for uid, a in acts.items():
            if a.get("type") == "buy":
                sow_id, sow_buy_target = uid, a["target"]
        if sow_buy_target is not None:
            t = self.players[sow_buy_target]
            t.role_key = "mafia"          # تبدیل به مافیای ساده
            t.bought = True
            self.mafia_ids.add(t.user_id)
            if sow_id is not None:
                self.players[sow_id].used_ability = True   # خریدش را انجام داد
            # در شبی که ساول می‌خرد، مافیا شلیک ندارد
            acts = {k: v for k, v in acts.items()
                    if not (isinstance(v, dict) and v.get("type") == "kill")}
            report["messages"].append("یک شهروند به مافیای ساده تبدیل شد.")

        # ۳) سیو دکتر
        saved = set()
        for uid, a in acts.items():
            if a.get("type") == "save":
                saved.add(a["target"])
                if a["target"] == uid:
                    self.players[uid].self_save_used = True

        # ۴) شلیک شب مافیا
        kill_target = None
        for uid, a in acts.items():
            if a.get("type") == "kill":
                kill_target = a["target"]
        if kill_target is not None:
            t = self.players[kill_target]
            if t.user_id in saved:
                report["messages"].append(f"{t.display()} امشب سیو شد.")
            elif t.vest > 0:
                t.vest -= 1
                report["messages"].append(f"{t.display()} جلیقه‌اش را از دست داد.")
            else:
                self._kill(t, cause="mafia")
                report["deaths"].append(t.display())

        # ۵) تیر لئون
        shoot_target = None
        shooter_id: Optional[int] = None
        for uid, a in acts.items():
            if a.get("type") == "shoot":
                shoot_target = a["target"]
                shooter_id = uid
                self.players[uid].shots_left -= 1
        if shoot_target is not None and shooter_id is not None:
            t = self.players[shoot_target]
            if t.is_mafia:
                if t.vest > 0:
                    t.vest -= 1
                    report["messages"].append(f"{t.display()} جلیقه‌اش را از دست داد.")
                else:
                    self._kill(t, cause="leon")
                    report["deaths"].append(t.display())
            else:
                shooter = self.players[shooter_id]
                self._kill(shooter, cause="leon_miss")
                report["deaths"].append(shooter.display())
                report["messages"].append("لئون اشتباه شلیک کرد و خودش حذف شد.")

        # ۶) حس ششم پدرخوانده
        for uid, a in acts.items():
            if a.get("type") == "sixth":
                t = self.players[a["target"]]
                if t.role_key == a["guess"]:
                    self._kill(t, cause="sixth")
                    report["deaths"].append(t.display())
                    report["messages"].append("پدرخوانده با حس ششم درست حدس زد.")
                else:
                    report["messages"].append("حس ششم پدرخوانده خطا رفت.")

        # ۷) استعلام هم‌شهری کین
        for uid, a in acts.items():
            if a.get("type") == "investigate":
                t = self.players[a["target"]]
                if t.is_mafia:
                    t.revealed_side = "mafia"
                    self.players[uid].self_save_used = True   # قابلیت مصرف شد
                    report["messages"].append(
                        f"{t.display()} به‌عنوان مافیا افشا شد. "
                        "هم‌شهری کین شب بعد با تیر غیب کشته خواهد شد."
                    )
                    report["deaths"].append(self.players[uid].display())
                    self._kill(self.players[uid], cause="kane")
                else:
                    self.players[uid].self_save_used = True
                    report["messages"].append("هم‌شهری کین هدفش مافیا نبود.")

        # ۸) احضار کنستانتین
        for uid, a in acts.items():
            if a.get("type") == "revive":
                t = self.players[a["target"]]
                if not t.alive:
                    t.alive = True
                    t.death_cause = ""
                    self.players[uid].self_save_used = True
                    self.dead = [d for d in self.dead if d.user_id != t.user_id]
                    report["revived"].append(t.display())

        self.phase = Phase.DAWN
        self.public_deaths.extend(report["deaths"])
        return report

    def _kill(self, p: Player, cause: str) -> None:
        if not p.alive:
            return
        p.alive = False
        p.death_cause = cause
        if cause in ("mafia", "leon", "sixth", "lynch"):
            self.dead.append(p)

    # ------------------------------------------------------------------
    # روز
    # ------------------------------------------------------------------
    def _enter_day(self) -> None:
        self.day = max(1, self.day)
        self.phase = Phase.SPEECH
        self.speech_order = [p.user_id for p in sorted(self.alive(),
                                                       key=lambda x: x.seat)]
        self.rng.shuffle(self.speech_order)
        self.speech_index = 0
        self.challenge_used = []
        self.nominations = []
        self.votes = []
        self.vote_round = 1
        self.candidate = None

    def start_day_after_dawn(self) -> None:
        """از فاز سپیده به صحبت روز."""
        self.day += 1
        self.phase = Phase.SPEECH
        self.speech_order = [p.user_id for p in sorted(self.alive(),
                                                       key=lambda x: x.seat)]
        self.rng.shuffle(self.speech_order)
        self.speech_index = 0
        self.challenge_used = []
        self.nominations = []
        self.votes = []
        self.vote_round = 1
        self.candidate = None

    # ---------- صحبت ----------
    def current_speaker(self) -> Optional[Player]:
        while self.speech_index < len(self.speech_order):
            uid = self.speech_order[self.speech_index]
            p = self.players.get(uid)
            if p and p.alive:
                return p
            self.speech_index += 1
        return None

    def advance_speech(self) -> Optional[Player]:
        self.speech_index += 1
        return self.current_speaker()

    def start_nomination(self) -> None:
        self.phase = Phase.NOMINATE

    # ---------- نامزدی ----------
    def nominate(self, user_id: int, target_id: int) -> None:
        self.require_phase(Phase.NOMINATE)
        self.alive_player(user_id)
        t = self.alive_player(target_id)
        if target_id == user_id:
            raise GameError("به خودتان نمی‌توانید رأی بدهید.")
        if target_id in self.nominations:
            raise GameError("این بازیکن قبلاً نامزد شده است.")
        if len(self.nominations) >= 3:
            raise GameError("حداکثر سه نامزد برای هر روز کافی است.")
        self.nominations.append(target_id)

    def start_vote(self) -> None:
        self.require_phase(Phase.NOMINATE)
        if not self.nominations:
            raise GameError("هیچ نامزدی ثبت نشده است.")
        self.phase = Phase.VOTE
        self.votes = []

    # ---------- رأی ----------
    def vote(self, user_id: int, target_id: int) -> None:
        self.require_phase(Phase.VOTE, Phase.RUNOFF)
        voter = self.alive_player(user_id)
        if not self.rules.mafia_day_vote and voter.is_mafia:
            raise GameError("در این سناریو مافیا در روز رأی نمی‌دهد.")
        if target_id not in self.nominations:
            raise GameError("این بازیکن نامزد نیست.")
        if not self.players[target_id].alive:
            raise GameError("این بازیکن زنده نیست.")
        self.votes = [v for v in self.votes if v.voter != user_id]
        self.votes.append(Vote(voter=user_id, target=target_id))

    def vote_tally(self) -> dict[int, int]:
        tally: dict[int, int] = {n: 0 for n in self.nominations}
        for v in self.votes:
            tally[v.target] = tally.get(v.target, 0) + 1
        return tally

    def eligible_voters(self) -> int:
        """چند نفر می‌توانند رأی بدهند (با احترام به قاعدهٔ رأی مافیا)."""
        n = 0
        for p in self.alive():
            if not self.rules.mafia_day_vote and p.is_mafia:
                continue
            n += 1
        return n

    def close_vote(self) -> dict:
        """نتیجهٔ رأی‌گیری را می‌سنجد."""
        self.require_phase(Phase.VOTE, Phase.RUNOFF)
        tally = self.vote_tally()
        if not tally:
            self.phase = Phase.LYNCH
            self.last_lynched = None
            return {"result": "no_votes", "tally": tally}

        top = max(tally.values())
        leaders = [n for n, v in tally.items() if v == top]

        threshold = self.rules.lynch_threshold
        eligible = self.eligible_voters()

        if threshold == "majority" and top * 2 <= eligible:
            self.phase = Phase.LYNCH
            self.last_lynched = None
            return {"result": "no_majority", "tally": tally}

        if threshold == "none":
            self.phase = Phase.LYNCH
            self.last_lynched = None
            return {"result": "no_lynch_rule", "tally": tally}

        if len(leaders) > 1:
            rule = self.rules.tie_rule
            if rule == "none":
                self.phase = Phase.LYNCH
                self.last_lynched = None
                return {"result": "tie_none", "tally": tally}
            if rule == "last":
                winner = max(leaders, key=lambda n: self.nominations.index(n))
            else:
                winner = self.rng.choice(leaders)
        else:
            winner = leaders[0]

        self.candidate = winner
        if self.rules.runoff and top * 2 <= eligible:
            # اجماع کامل نیست → دفاعیه
            self.phase = Phase.DEFENSE
            return {"result": "defense", "candidate": winner, "tally": tally}

        self.phase = Phase.DEFENSE if self.rules.defense_seconds > 0 else Phase.LYNCH
        if self.phase == Phase.LYNCH:
            return self._do_lynch(winner, tally)
        return {"result": "defense", "candidate": winner, "tally": tally}

    def finish_defense(self) -> dict:
        """پایان دفاعیه → رأی‌گیری نهایی (runoff)."""
        self.require_phase(Phase.DEFENSE)
        if self.candidate is None:
            self.phase = Phase.LYNCH
            return {"result": "no_candidate"}
        self.phase = Phase.RUNOFF
        self.nominations = [self.candidate]
        self.votes = []
        return {"result": "runoff", "candidate": self.candidate}

    def close_runoff(self) -> dict:
        self.require_phase(Phase.RUNOFF)
        tally = self.vote_tally()
        eligible = self.eligible_voters()
        top = max(tally.values()) if tally else 0
        if self.rules.lynch_threshold == "majority" and top * 2 <= eligible:
            self.phase = Phase.LYNCH
            self.last_lynched = None
            return {"result": "no_majority", "tally": tally}
        if self.candidate is None or top == 0:
            self.phase = Phase.LYNCH
            self.last_lynched = None
            return {"result": "no_votes", "tally": tally}
        return self._do_lynch(self.candidate, tally)

    def _do_lynch(self, target_id: int, tally: dict) -> dict:
        t = self.players[target_id]
        self._kill(t, cause="lynch")      # هم alive=False، هم ثبت در dead
        self.phase = Phase.LYNCH
        self.last_lynched = target_id
        if t.role.reveal_on_death and self.rules.reveal_on_death:
            t.revealed_side = t.side.value
        return {"result": "lynched", "target": target_id,
                "role": t.role_key, "tally": tally}

    # ------------------------------------------------------------------
    # برد و باخت
    # ------------------------------------------------------------------
    def check_winner(self) -> Optional[str]:
        """
        مافیا برنده است اگر تعدادش ≥ شهروندان (با در نظر گرفتن نوستراداموس
        در سایدی که انتخاب کرده). شهر برنده است اگر همهٔ مافیا حذف شوند.
        """
        alive = self.alive()
        mafia = [p for p in alive if p.is_mafia]
        # مافیا فقط اعدام/شلیک شده و هیچ مافیای زنده‌ای نمانده
        if not mafia:
            self.winner = "town"
            self.phase = Phase.FINISHED
            return self.winner

        town = 0
        for p in alive:
            if p.is_mafia:
                continue
            if p.role_key == "nostradamus":
                if p.nost_side == "mafia":
                    continue
                town += 1
            else:
                town += 1

        if len(mafia) >= town:
            self.winner = "mafia"
            self.phase = Phase.FINISHED
            return self.winner
        return None

    def declare_draw(self, reason: str = "سقف روزها") -> str:
        """پایان بدون برنده (مثلاً وقتی سقف روزها پر شود)."""
        self.winner = "draw"
        self.phase = Phase.FINISHED
        self.draw_reason = reason
        return self.winner

    def nostradamus_wins(self) -> bool:
        for p in self.players.values():
            if p.role_key == "nostradamus" and p.nost_side:
                return p.nost_side == self.winner
        return False

    # ------------------------------------------------------------------
    # کمکی‌ها برای UI
    # ------------------------------------------------------------------
    def mafia_team(self) -> list[Player]:
        return [p for p in self.players.values() if p.is_mafia]

    def all_mafia_keys(self) -> list[str]:
        return sorted({p.role_key for p in self.players.values() if p.is_mafia})

    def public_status(self) -> str:
        alive = self.alive()
        return (f"روز {self.day} · {self.phase.value} · "
                f"{len(alive)} نفر زنده")

    def history_text(self) -> str:
        return "\n".join(self.public_deaths) if self.public_deaths else "—"
