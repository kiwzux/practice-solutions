# Кейс 1. Поиск нетипичного поведения заявок

В журнале из 1 000 заявок выявлено 98 отклонений у 90 заявок.

- Отчёт в [Markdown](report.md), [Word](report.docx) и [PDF](report.pdf).
- [Код анализа](analyze.py), [таблица отклонений](anomalies.csv) и [вывод скрипта](run_log.txt).
- [Условие](task.md) и [описание журнала](dataset_description.md).

## Запуск

Скачайте [журнал событий](https://github.com/kiwzux/practice-task-1/blob/main/students.csv) и сохраните его в этой папке как `students.csv`. Из папки `case-1` выполните команды.

```bash
python3 -m pip install -r requirements.txt
python3 analyze.py > run_log.txt
```
