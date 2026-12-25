# Практика, 2 курс

[Знакомство с ООО «Синаптик»](znakomstvo.md) · [Общий отчёт по трём кейсам](solution.md)

| Кейс | Отчёт | Код и результаты |
| --- | --- | --- |
| 1. Поиск нетипичного поведения заявок на закупку | [Markdown](case-1/report.md) · [Word](report.docx) · [PDF](case-1/report.pdf) | [Код](analyze.py) · [98 отклонений](anomalies.csv) · [Журнал событий](https://github.com/kiwzux/practice-task-1/blob/main/students.csv) · [Вывод скрипта](case-1/run_log.txt) |
| 2. Восстановление процесса закупки | [Markdown](report.md) · [PDF](case-2/report.pdf) | [Код](discover.py) · [Схема](schema.png) · [Варианты](variants.csv) · [Переходы](student_transitions.csv) · [Журнал событий](https://github.com/kiwzux/practice-task-2/blob/main/students%20%282%29.csv) |
| 3. Продуктовые гипотезы по данным сервиса | [Markdown](case-3/report.md) · [Word](report_analitika.docx) | [Код и инструкция](case-3/README.md) · [Агрегированные результаты](case-3/results/) · [Описание данных](case-3/DATA.md) |

![Схема процесса закупки, восстановленная во втором кейсе](schema.png)

## Запуск первых двух кейсов

Скачайте журналы по ссылкам в таблице и сохраните их в корне репозитория под именами `students.csv` и `students (2).csv`. Нужны Python 3 и Graphviz с командой `dot` для построения схем второго кейса. Выполните команды из корня репозитория.

```bash
python3 -m pip install -r requirements.txt
python3 analyze.py > case-1/run_log.txt
python3 discover.py
```

Для полного пересчёта третьего кейса требуется исходная выгрузка. Порядок её подготовки описан в [инструкции третьего кейса](case-3/DATA.md).
