"""Coins, the answer streak, the shop, seasonal skins and the 50/50 hint
(PRG-06, PRG-07, PRG-08)."""

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from src.db import SessionLocal
from src.models.schemas import Answer
from src.models.tables import WalletRow
from src.progress import rewards, shop
from tests.exams.helpers import API, answer_key, check, make_exam, practise_all, start


def _answers(*credits: float) -> list[Answer]:
    return [Answer(question_id=i, answer="x", credit=c) for i, c in enumerate(credits)]


def _give_coins(coins: int) -> None:
    with SessionLocal() as db:
        db.execute(update(WalletRow).values(coins=coins))
        db.commit()


# --- Pure rules ---


def test_coins_for_finishing_and_right_answers():
    result = rewards.reward(_answers(1, 1, 0, 1), streak=0, shields=0, double=False)
    assert (result.base, result.right_answers, result.total) == (10, 3, 13)
    assert result.streak_after == 1  # reset by the wrong one, then one right


def test_too_few_answers_earn_nothing():
    assert rewards.reward(_answers(1, 1), streak=0, shields=0, double=False).total == 0


def test_streak_bonus_every_ten():
    result = rewards.reward(_answers(*[1] * 5), streak=15, shields=0, double=False)
    assert result.streak_after == 20 and result.streak_bonus == 10  # reached 20 → +10


def test_shield_keeps_the_streak():
    result = rewards.reward(_answers(1, 0, 1), streak=8, shields=1, double=False)
    assert result.shield_used == 1 and result.streak_after == 10 and result.streak_bonus == 5


def test_double_coins():
    assert rewards.reward(_answers(1, 1, 1), 0, 0, double=True).total == 26


def test_skipped_answers_leave_the_streak():
    answers = _answers(1, 1, 1) + [Answer(question_id=9, answer="", credit=0)]
    assert rewards.reward(answers, 0, 0, False).streak_after == 3


@pytest.mark.parametrize(
    ("today", "christmas", "tet"),
    [
        (date(2026, 11, 15), False, False),
        (date(2026, 12, 6), True, False),
        (date(2027, 1, 25), False, True),
    ],
)
def test_seasonal_items(today, christmas, tet):
    items = {i.id: i for i in rewards.catalogue(today)}
    assert items["santa_hat"].on_sale is christmas
    assert items["ao_dai"].on_sale is tet
    assert items["santa_hat"].available_from.month == 12
    assert items["glasses"].on_sale


def test_equipped_rules():
    owned = {"glasses", "beanie", "grad_cap"}
    assert rewards.check_equipped(["glasses", "beanie"], owned) == ["glasses", "beanie"]
    for bad in (["beanie", "grad_cap"], ["scarf"], ["double_coins"], ["nope"]):
        with pytest.raises(ValueError):
            rewards.check_equipped(bad, owned | {"double_coins"})


# --- API ---


def test_finishing_an_attempt_pays_coins(signed_in: TestClient):
    assert signed_in.get(f"{API}/progress/wallet").json()["coins"] == 0
    exam = make_exam(signed_in, n=5)
    result = practise_all(signed_in, exam["id"])
    reward = result["attempt"]["reward"]
    assert reward["total"] == 15 and reward["streak_after"] == 5
    wallet = signed_in.get(f"{API}/progress/wallet").json()
    assert wallet["coins"] == 15 and wallet["answer_streak"] == 5
    assert wallet["recent"][0]["reason"] == "attempt_done"


def test_buy_and_equip(signed_in: TestClient):
    signed_in.get(f"{API}/progress/wallet")
    poor = signed_in.post(f"{API}/progress/shop/buy", json={"item_id": "glasses"})
    assert poor.status_code == 409 and poor.json()["error"]["code"] == "NOT_ENOUGH_COINS"
    _give_coins(100)
    res = signed_in.post(f"{API}/progress/shop/buy", json={"item_id": "glasses"})
    assert res.status_code == 200 and res.json()["coins"] == 65
    again = signed_in.post(f"{API}/progress/shop/buy", json={"item_id": "glasses"})
    assert again.json()["error"]["code"] == "ALREADY_OWNED"
    res = signed_in.put(f"{API}/progress/wallet/equipped", json={"equipped": ["glasses"]})
    assert res.status_code == 200 and res.json()["equipped"] == ["glasses"]
    res = signed_in.put(f"{API}/progress/wallet/equipped", json={"equipped": ["beanie"]})
    assert res.status_code == 422  # not owned


def test_seasonal_item_only_in_season(signed_in: TestClient, monkeypatch):
    signed_in.get(f"{API}/progress/wallet")
    _give_coins(500)
    monkeypatch.setattr(shop, "local_today", lambda: date(2026, 11, 15))
    res = signed_in.post(f"{API}/progress/shop/buy", json={"item_id": "santa_hat"})
    assert res.json()["error"]["code"] == "NOT_ON_SALE"
    monkeypatch.setattr(shop, "local_today", lambda: date(2026, 12, 6))
    assert (
        signed_in.post(f"{API}/progress/shop/buy", json={"item_id": "santa_hat"}).status_code == 200
    )
    items = {i["id"]: i for i in signed_in.get(f"{API}/progress/shop").json()["items"]}
    assert items["santa_hat"]["on_sale"]


def test_double_coins_and_shield_are_used(signed_in: TestClient):
    signed_in.get(f"{API}/progress/wallet")
    _give_coins(200)
    for item in ("double_coins", "streak_shield"):
        assert signed_in.post(f"{API}/progress/shop/buy", json={"item_id": item}).status_code == 200
    exam = make_exam(signed_in, n=5)
    result = practise_all(signed_in, exam["id"])
    assert result["attempt"]["reward"]["doubled"] and result["attempt"]["reward"]["total"] == 30
    owned = {
        o["item_id"]: o["quantity"] for o in signed_in.get(f"{API}/progress/wallet").json()["owned"]
    }
    assert "double_coins" not in owned and owned["streak_shield"] == 1  # shield not needed


def test_fifty_fifty(signed_in: TestClient):
    exam = make_exam(signed_in, types=("multiple_choice",))
    key = answer_key(exam["id"])
    aid = start(signed_in, exam["id"])["id"]
    qid = next(iter(key))
    url = f"{API}/attempts/{aid}/fifty-fifty"
    assert signed_in.post(url, json={"question_id": qid}).json()["error"]["code"] == "NO_ITEM"
    signed_in.get(f"{API}/progress/wallet")
    _give_coins(100)
    signed_in.post(f"{API}/progress/shop/buy", json={"item_id": "fifty_fifty"})
    res = signed_in.post(url, json={"question_id": qid})
    assert res.status_code == 200, res.text
    hint = res.json()
    assert len(hint["hidden"]) == 2 and key[qid] not in hint["hidden"] and hint["left"] == 0
    assert signed_in.post(url, json={"question_id": qid}).json()["hidden"] == hint["hidden"]
    res = check(signed_in, aid, qid, key[qid])
    answer = next(a for a in res.json()["attempt"]["answers"] if a["question_id"] == qid)
    assert answer["hidden_options"] == hint["hidden"]


def test_no_fifty_fifty_in_the_real_exam(signed_in: TestClient):
    exam = make_exam(signed_in, types=("multiple_choice",))
    practise_all(signed_in, exam["id"])
    aid = start(signed_in, exam["id"], "exam")["id"]
    qid = signed_in.get(f"{API}/attempts/{aid}/questions").json()[0]["id"]
    res = signed_in.post(f"{API}/attempts/{aid}/fifty-fifty", json={"question_id": qid})
    assert res.json()["error"]["code"] == "NO_HINTS"
