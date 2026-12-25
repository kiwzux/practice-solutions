"""Поиск нетипичного поведения заявок на закупку.

Запуск:  python3 analyze.py            (нужны pandas, numpy)
Вход:    students.csv (рядом со скриптом)
Выход:   anomalies.csv, а в консоль — проверки качества данных,
         профиль «нормы» и пороги, по которым отбирались кандидаты.
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
CUTOFF = pd.Timestamp("2026-07-01 00:00:00")  # срез, локальное время UTC+03:00
WORK_START, WORK_END = 9, 18                  # рабочий календарь пн–пт 09–18

ACT = {
    "Регистрация заявки": "R",
    "Проверка заявки": "C",
    "Согласование руководителем": "M",
    "Доработка заявки": "D",
    "Согласование бюджета": "B",
    "Проверка договора": "L",
    "Исполнение заявки": "P",
    "Внеплановая проверка": "A",
    "Завершение": "E",
}
EXPECTED_ROLE = {
    "Проверка заявки": "specialist",
    "Согласование руководителем": "manager",
    "Доработка заявки": "requester",
    "Согласование бюджета": "finance",
    "Проверка договора": "legal",
    "Исполнение заявки": "procurement",
    "Внеплановая проверка": "auditor",
}
RT_RU = {"standard": "обычных", "urgent": "срочных", "contract": "договорных"}


# ---------------------------------------------------------------- утилиты
def work_hours(a: pd.Timestamp, b: pd.Timestamp) -> float:
    """Рабочие часы между a и b по календарю пн–пт 09:00–18:00."""
    if pd.isna(a) or pd.isna(b) or b <= a:
        return 0.0
    total, day = 0.0, a.normalize()
    while day <= b:
        if day.weekday() < 5:
            s = max(a, day + pd.Timedelta(hours=WORK_START))
            e = min(b, day + pd.Timedelta(hours=WORK_END))
            if e > s:
                total += (e - s).total_seconds()
        day += pd.Timedelta(days=1)
    return total / 3600


def fmt_h(h: float) -> str:
    if h < 1 / 60:
        return f"{h * 3600:.0f} с"
    if h < 1:
        return f"{h * 60:.0f} мин"
    return f"{h:.1f} раб. ч"


def section(title: str) -> None:
    print(f"\n=== {title} ===")


# ---------------------------------------------------------------- загрузка
df = pd.read_csv(HERE / "students.csv", encoding="utf-8-sig", dtype=str)
df["EventIndex"] = df["EventIndex"].astype(int)
df["Amount"] = df["Amount"].astype(float)
ts = pd.to_datetime(df["Timestamp"])
assert (df["Timestamp"].str[-6:] == "+03:00").all(), "ожидался единый пояс +03:00"
df["ts"] = ts.dt.tz_localize(None)  # все отметки в +03:00 → работаем в локальном времени
df = df.sort_values(["ProcessInstanceId", "EventIndex"]).reset_index(drop=True)
df["code"] = df["ActivityName"].map(ACT)

# ---------------------------------------------------------------- качество данных
section("Качество данных")
g = df.groupby("ProcessInstanceId")
print("событий:", len(df), "| процессов:", df.ProcessInstanceId.nunique())
print("дубликаты EventId:", df.EventId.duplicated().sum())
print("EventIndex непрерывен 1..n:",
      g.EventIndex.apply(lambda s: list(s) == list(range(1, len(s) + 1))).all())
print("время не убывает по EventIndex:", g.ts.apply(lambda s: s.is_monotonic_increasing).all())
print("RequestType/Amount постоянны в процессе:",
      (g.RequestType.nunique() == 1).all() and (g.Amount.nunique() == 1).all())
print("версии шаблона:", df.TemplateVersion.unique().tolist())
print("события после среза:", (df.ts > CUTOFF).sum())
print("ActivityId ↔ ActivityName 1:1:",
      df.groupby("ActivityName").ActivityId.nunique().max() == 1)
print("разные инициаторы процессов:",
      df[df.EventType == "process_started"].UserId.nunique())
h = df[df.EventType.isin(["task_created", "task_completed"])]
print("события вне рабочего времени/в выходные:",
      ((h.ts.dt.hour < WORK_START) | (h.ts.dt.hour >= WORK_END) | (h.ts.dt.weekday >= 5)).sum())
print("пользователи с >1 ролью:",
      (df.dropna(subset=["UserId"]).groupby("UserId").Role.nunique() > 1).sum())

# Исходную выгрузку сохраняем для проверки качества. Поведение и длительности
# анализируем только по событиям, известным на дату среза.
raw_df = df
df = raw_df[raw_df.ts <= CUTOFF].copy()
g = df.groupby("ProcessInstanceId")
section("Состояние на срез 01.07.2026 00:00")
print("событий на срез:", len(df))

# ---------------------------------------------------------------- задания
created = df[df.EventType == "task_created"].set_index("TaskId")
closed = df[df.EventType == "task_completed"].set_index("TaskId")
print("закрытий без создания:", len(closed.index.difference(created.index)))
tasks = created[["ProcessInstanceId", "ActivityName", "RequestType", "ts", "EventIndex"]].join(
    closed[["ts", "UserId", "Role", "Result"]], rsuffix="_c")
tasks["open"] = tasks.ts_c.isna()
tasks["cal_h"] = (tasks.ts_c - tasks.ts).dt.total_seconds() / 3600
tasks["work_h"] = [work_hours(a, b) if not pd.isna(b) else np.nan
                   for a, b in zip(tasks.ts, tasks.ts_c)]
tasks["lower_bound_h"] = [work_hours(a, CUTOFF) if is_open else np.nan
                          for a, is_open in zip(tasks.ts, tasks.open)]
tasks["sec"] = tasks.cal_h * 3600

starts = df[df.EventType == "process_started"].set_index("ProcessInstanceId")
initiator = starts.UserId
rtype = starts.RequestType
amount = starts.Amount
outcome = df[df.EventType == "process_completed"].set_index("ProcessInstanceId").Result
open_processes = starts.index.difference(outcome.index)
print("завершены на срез:", len(outcome), "| открыты на срез:", len(open_processes))


def trace(gr: pd.DataFrame) -> list[str]:
    """Последовательность закрытых заданий: код этапа + результат."""
    c = gr[gr.EventType == "task_completed"]
    return [code + {"accept": "", "return": "↩", "reject": "✗"}[r]
            for code, r in zip(c.code, c.Result)]


traces = g.apply(trace)
open_step = tasks[tasks.open].set_index("ProcessInstanceId").ActivityName

# ---------------------------------------------------------------- профиль нормы
section("Типичные маршруты (по типам заявок)")
route = traces.apply(" ".join) + pd.Series(
    {p: (" → открыт: " + open_step[p]) if p in open_step.index else
     " → " + outcome.get(p, "открыт: следующее задание ещё не создано") for p in traces.index})
for rt_, part in route.groupby(rtype):
    vc = part.value_counts()
    print(f"\n{rt_}: {len(part)} заявок")
    print(vc.head(4).to_string())

closed_t = tasks[~tasks.open]
section("Длительность заданий, рабочие часы (медиана / p95 / p99 / max)")
prof = closed_t.groupby(["ActivityName", "RequestType"]).work_h.agg(
    n="size", med="median", p95=lambda s: s.quantile(.95),
    p99=lambda s: s.quantile(.99), mx="max",
    q1=lambda s: s.quantile(.25), q3=lambda s: s.quantile(.75))
# Порог «затянутого» задания в группе (этап × тип заявки): одновременно
# Q3 + 3·IQR (статистически крайнее значение, устойчиво к самим выбросам)
# и > 5 медиан (выбранный критерий практически значимой задержки).
# Ночи и выходные уже исключены из рабочих часов.
LONG_X_MEDIAN = 5
prof["long_thr"] = np.maximum(prof.q3 + 3 * (prof.q3 - prof.q1), LONG_X_MEDIAN * prof.med)
print(prof.round(2).to_string())

# Порог «мгновенного» закрытия: разрыв в распределении.
fast_thr_s = 60
gap = closed_t[closed_t.sec >= fast_thr_s].groupby("ActivityName").sec.min()
print(f"\nминимальная длительность среди заданий ≥ {fast_thr_s} с, по этапам (сек):")
print(gap.round(0).to_string())
print("заданий короче", fast_thr_s, "с:", (closed_t.sec < fast_thr_s).sum())

returns = traces.apply(lambda t: sum(x.endswith("↩") for x in t))
print("\nчисло возвратов на заявку:", returns.value_counts().sort_index().to_dict())

# ---------------------------------------------------------------- поиск отклонений
rows: list[tuple[str, str, str]] = []


def add(pid: str, kind: str, text: str) -> None:
    rows.append((pid, kind, text))


def med(act: str, rt_: str) -> float:
    return prof.loc[(act, rt_), "med"]


fulfilled = outcome[outcome == "fulfilled"].index
n_ful = rtype[fulfilled].value_counts().to_dict()
n_ful_with_m = rtype[[p for p in fulfilled if any(x[0] == "M" for x in traces[p])]].value_counts().to_dict()
n_p_last = sum(traces[p][-1][0] == "P" for p in fulfilled)


def num(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ")


def amount_rank(pid: str) -> str:
    q = (amount < amount[pid]).mean() * 100
    return f"{q:.0f}-й перцентиль сумм (медиана {num(amount.median())})"


audited = [p for p in traces.index if any(x[0] == "A" for x in traces[p])]
audit_q = [(amount < amount[audited].min()).mean() * 100, (amount < amount[audited].max()).mean() * 100]
n_normal_returns_max = 1  # из распределения: 0 или 1 возврат у 99,2 % заявок
normal_returns_pct = f"{100 * returns.le(n_normal_returns_max).mean():.1f}".replace(".", ",")
for pid, tr in traces.items():
    rt_ = rtype[pid]
    codes = [x[0] for x in tr]
    res = outcome.get(pid)
    ptasks = tasks[tasks.ProcessInstanceId == pid].sort_values("EventIndex")

    # 1. Пропуск согласования руководителем
    if res == "fulfilled" and "M" not in codes:
        add(pid, "Пропуск согласования руководителем",
            f"Нарушение процесса: заявка ({rt_}) исполнена (fulfilled), но этапа "
            f"«Согласование руководителем» нет ни разу; после «Проверки заявки» сразу "
            f"«Согласование бюджета». Маршрут: {' '.join(tr)}. "
            f"У {n_ful_with_m[rt_]} из {n_ful[rt_]} исполненных {RT_RU[rt_]} заявок решение руководителя есть.")

    # 2. Нарушение порядка: исполнение до бюджета / до юриста
    if "P" in codes:
        ip = codes.index("P")
        late = [ACT_RU for ACT_RU, c in (("бюджета", "B"), ("договора юристом", "L"))
                if c in codes and codes.index(c) > ip]
        if late:
            add(pid, "Исполнение до обязательной проверки",
                f"Нарушение порядка: «Исполнение заявки» закрыто раньше, чем проверка "
                f"{' и '.join(late)} (маршрут {' '.join(tr)}). По схеме закупщик "
                f"исполняет заявку только после бюджета{' и юриста' if rt_ == 'contract' else ''}; "
                f"у {n_p_last} из {sum(n_ful.values())} исполненных заявок исполнение — последний этап.")

    # 3. Юридическая проверка: наличие/отсутствие по типу
    if res == "fulfilled" and rt_ == "contract" and "L" not in codes:
        add(pid, "Нет юридической проверки договора",
            f"Нарушение: договорная заявка исполнена без этапа «Проверка договора». Маршрут: {' '.join(tr)}.")
    if rt_ != "contract" and "L" in codes:
        add(pid, "Лишняя юридическая проверка",
            f"Заявка типа {rt_} прошла «Проверку договора», которая предусмотрена только для contract.")

    # 4. Повторная проверка без возврата
    done_seq = ptasks[~ptasks.open].reset_index()
    for i in range(1, len(codes)):
        if codes[i] == "C" and codes[i - 1] == "C":
            u1, u2 = done_seq.UserId[i - 1][:8], done_seq.UserId[i][:8]
            add(pid, "Повторная проверка без возврата",
                f"Нарушение маршрута: «Проверка заявки» выполнена дважды подряд "
                f"(два разных задания, исполнители {u1}… и {u2}…), хотя между ними "
                f"не было возврата руководителем и "
                f"доработки. Обычно повторная проверка бывает только после цикла «возврат → доработка». "
                f"Маршрут: {' '.join(tr)}.")
            break

    # 5. Многократные возвраты на доработку
    if returns[pid] > n_normal_returns_max:
        add(pid, "Многократные возвраты на доработку",
            f"Зацикливание: {returns[pid]} возвратов руководителем и столько же циклов "
            f"«доработка → проверка → руководитель» (итог: {res}). У {normal_returns_pct} % заявок 0 или 1 "
            f"возврат, промежуточных значений 2–4 в журнале нет — заявка резко выделяется. "
            f"Требует разбора причин (неустранённые замечания или формальные возвраты).")

    # 6. Логика результатов: продолжение после отказа / возврат без доработки
    for i, x in enumerate(tr):
        if x.endswith("✗") and i != len(tr) - 1:
            add(pid, "Продолжение после отказа",
                f"После отклонения руководителем выполнялись этапы: {' '.join(tr[i + 1:])}.")
        if x.endswith("↩") and (i + 1 < len(tr) and codes[i + 1] != "D"):
            add(pid, "Возврат без доработки",
                f"После возврата следующим этапом идёт {tr[i + 1]}, а не доработка.")

    # 7. Внеплановая проверка (аудит)
    if "A" in codes:
        pos = [i for i, c in enumerate(codes) if c == "A"]
        ctx = ", ".join(f"после «{[k for k, v in ACT.items() if v == codes[i - 1]][0]}»" for i in pos)
        add(pid, "Внеплановая проверка (требует обоснования)",
            f"Отклонение, требующее ручной проверки: этап «Внеплановая проверка» "
            f"(auditor) выполнен {len(pos)} раза: {ctx}. Это не предусмотрено базовой схемой; "
            f"встречается лишь в {traces.apply(lambda t: any(x[0] == 'A' for x in t)).sum()} из "
            f"{len(traces)} заявок. Сумма {num(amount[pid])} — {amount_rank(pid)}, "
            f"а суммы всех заявок с аудитом разбросаны от {audit_q[0]:.0f}-го до {audit_q[1]:.0f}-го "
            f"перцентиля, т.е. аудит не объясняется крупной суммой (как и типом заявки). "
            f"Сама редкость не доказывает нарушение — нужно основание проверки (ручная проверка).")

for pid, ptasks in tasks.groupby("ProcessInstanceId"):
    rt_ = rtype[pid]
    done = ptasks[~ptasks.open]

    # 8. Несоответствие роли исполнителя этапу / самосогласование
    for _, t in done.iterrows():
        exp = EXPECTED_ROLE[t.ActivityName]
        if t.Role != exp:
            self_ok = t.UserId == initiator[pid]
            add(pid, "Самосогласование заявителем" if self_ok and t.ActivityName ==
                "Согласование руководителем" else "Этап выполнен не той ролью",
                f"Нарушение разделения полномочий: задание «{t.ActivityName}» закрыто "
                f"пользователем {t.UserId[:8]}… с ролью {t.Role} (результат {t.Result}), "
                f"ожидается {exp}; из {(closed_t.ActivityName == t.ActivityName).sum()} таких заданий "
                f"{((closed_t.ActivityName == t.ActivityName) & (closed_t.Role == exp)).sum()} закрыты ролью {exp}."
                + (" Пользователь совпадает с инициатором заявки — согласование собственной заявки."
                   if self_ok else ""))

    # 9. Мгновенное закрытие нескольких заданий
    fast = done[done.sec < fast_thr_s]
    if len(fast) >= 2:
        acts = ", ".join(f"«{a}» {s:.0f} с" for a, s in zip(fast.ActivityName, fast.sec))
        add(pid, "Мгновенное закрытие заданий",
            f"Подозрение на формальное согласование/обход: {len(fast)} из {len(done)} заданий "
            f"закрыты менее чем за минуту после создания ({acts}). У остальных заявок "
            f"самое быстрое задание этого типа длится не менее 3 мин, а медиана, например, "
            f"согласования руководителем — {fmt_h(med('Согласование руководителем', rt_))}.")

    # 10. Аномально долгое закрытое задание
    for _, t in done.iterrows():
        thr = prof.loc[(t.ActivityName, rt_), "long_thr"]
        if t.work_h > thr:
            add(pid, f"Затянутый этап: {t.ActivityName}",
                f"Задание «{t.ActivityName}» длилось {t.work_h:.1f} раб. ч "
                f"({t.cal_h:.0f} календ. ч) при медиане {fmt_h(med(t.ActivityName, rt_))} "
                f"и 95-м перцентиле {fmt_h(prof.loc[(t.ActivityName, rt_), 'p95'])} для {RT_RU[rt_]} заявок; "
                f"порог max(Q3+3·IQR; 5 медиан) = {thr:.2f} раб. ч. Время включает ожидание, поэтому это "
                f"задержка в очереди, а не обязательно медленная работа сотрудника.")

    # 11. Зависшая незавершённая заявка
    for _, t in ptasks[ptasks.open].iterrows():
        thr = prof.loc[(t.ActivityName, rt_), "long_thr"]
        mx = prof.loc[(t.ActivityName, rt_), "mx"]
        if t.lower_bound_h > thr:
            add(pid, "Зависшая заявка",
                f"Заявка не завершена: задание «{t.ActivityName}» создано "
                f"{t.ts:%d.%m.%Y %H:%M} и на срез 01.07.2026 не закрыто уже "
                f"≥{t.lower_bound_h:.0f} раб. ч (≈{(CUTOFF - t.ts).days} дней), тогда как "
                f"максимум среди закрытых таких заданий — {mx:.1f} раб. ч. Сам факт открытости "
                f"не аномалия, но такое ожидание на порядки выше нормы.")

# 12. Качество выгрузки: события позже среза наблюдения
for pid, ev in raw_df[raw_df.ts > CUTOFF].groupby("ProcessInstanceId"):
    add(pid, "Качество данных: события после среза",
        f"Ошибка выгрузки, а не поведения процесса: {len(ev)} событ. "
        f"({', '.join(f'{a} / {e}' for a, e in zip(ev.ActivityName, ev.EventType))}) "
        f"датированы {ev.ts.min():%d.%m.%Y %H:%M}{'' if len(ev.ts.dt.strftime('%H:%M').unique()) == 1 else f'–{ev.ts.max():%H:%M}'}, т.е. позже среза "
        f"01.07.2026 00:00, хотя по описанию таких событий быть не должно. На срез заявка "
        f"фактически была открыта; длительности её последних этапов нужно перепроверить.")

# ---------------------------------------------------------------- вывод
out = pd.DataFrame(rows, columns=["ProcessInstanceId", "AnomalyType", "Explanation"])
out = out.drop_duplicates()
assert out.ProcessInstanceId.isin(starts.index).all()
out = out.sort_values(["AnomalyType", "ProcessInstanceId"])
out.to_csv(HERE / "anomalies.csv", index=False, encoding="utf-8")

section("Итог")
print("строк:", len(out), "| процессов-кандидатов:", out.ProcessInstanceId.nunique())
print(out.AnomalyType.value_counts().to_string())
print("\nоткрытые задания на срез:")
print(tasks[tasks.open][["ProcessInstanceId", "ActivityName", "RequestType", "ts",
                         "lower_bound_h"]].round({"lower_bound_h": 1}).to_string(index=False))
waiting = open_processes.difference(open_step.index)
print("\nоткрытые процессы, у которых следующее задание ещё не создано:", len(waiting))
print(g.tail(1).set_index("ProcessInstanceId").loc[waiting,
      ["ActivityName", "EventType", "ts"]].to_string())
