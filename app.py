import json
import re
import uuid
from typing import Any

import streamlit as st
import fitz  # PyMuPDF

st.set_page_config(page_title="HR Assistant", page_icon="🤖", layout="wide")

# -----------------------------
# Данные текущей демонстрационной сессии
# -----------------------------
for key, default in {
    "candidates": [],
    "vacancies": [],
    "applications": [],
}.items():
    if key not in st.session_state:
        st.session_state[key] = default


def pdf_text(pdf_bytes: bytes) -> str:
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        return "\n".join(page.get_text("text") for page in doc)


def normalize(text: str) -> str:
    text = str(text or "").lower().replace("ё", "е")
    return re.sub(r"\s+", " ", text).strip()


# Необязательная морфология. Если библиотека не установлена,
# приложение продолжит работать на нормализации и словаре синонимов.
@st.cache_resource
def get_morph():
    try:
        import pymorphy3
        return pymorphy3.MorphAnalyzer()
    except Exception:
        return None


MORPH = get_morph()


def lemma_set(text: str) -> set[str]:
    words = re.findall(r"[a-zа-яё0-9+#.]{2,}", normalize(text))
    if MORPH is None:
        return set(words)
    result = set()
    for word in words:
        try:
            parsed = MORPH.parse(word)[0]
            result.add(parsed.normal_form.replace("ё", "е"))
        except Exception:
            result.add(word)
    return result

SYNONYM_GROUPS = [
    # 1. Коммуникабельность и общение
    {"коммуникабельность", "коммуникабельный", "общительность", "общительный",
     "дружелюбие", "дружелюбность", "дружелюбный", "доброжелательность",
     "доброжелательный", "приветливость", "приветливый",
     "умение общаться", "легко нахожу общий язык", "контактность",
     "открытость в общении", "навыки общения"},

    # 2. Работа в команде
    {"командная работа", "работа в команде", "командный игрок",
     "умение работать в коллективе", "взаимодействие с коллегами",
     "коллективная работа", "командное взаимодействие",
     "умение работать совместно", "сотрудничество"},

    # 3. Ответственность
    {"ответственность", "ответственный", "ответственная",
     "надежность", "надежный", "исполнительность", "исполнительный",
     "добросовестность", "добросовестный", "обязательность",
     "выполнение обязательств", "готовность отвечать за результат"},

    # 4. Организованность
    {"организованность", "организованный", "организованная",
     "самоорганизация", "планирование", "умение планировать",
     "структурированность", "системность", "системный подход",
     "управление временем", "тайм-менеджмент"},

    # 5. Внимательность
    {"внимательность", "внимательный", "внимательная",
     "аккуратность", "аккуратный", "точность", "точный",
     "скрупулезность", "наблюдательность", "усидчивость",
     "внимание к деталям", "работа с деталями"},

    # 6. Обучаемость
    {"обучаемость", "быстро обучаюсь", "быстрое обучение",
     "способность к обучению", "готовность учиться",
     "легко осваиваю новое", "быстрое освоение навыков",
     "стремление к развитию", "саморазвитие",
     "непрерывное обучение"},

    # 7. Инициативность
    {"инициативность", "инициативный", "инициативная",
     "проактивность", "проактивный", "самостоятельность",
     "самостоятельный", "предприимчивость", "активная позиция",
     "предложение новых идей", "готовность проявлять инициативу"},

    # 8. Лидерство
    {"лидерство", "лидерские качества", "лидерские навыки",
     "руководство", "управление командой", "руководство коллективом",
     "организация команды", "управленческие навыки",
     "управление персоналом", "координация сотрудников"},

    # 9. Стрессоустойчивость
    {"стрессоустойчивость", "стрессоустойчивый",
     "устойчивость к стрессу", "работа в стрессовых условиях",
     "умение работать под давлением", "сохранение спокойствия",
     "эмоциональная устойчивость", "самообладание",
     "способность работать в напряженной обстановке"},

    # 10. Многозадачность
    {"многозадачность", "многозадачный", "умение работать в режиме многозадачности",
     "выполнение нескольких задач одновременно",
     "работа с несколькими проектами", "параллельное выполнение задач",
     "переключение между задачами"},

    # 11. Аналитическое мышление
    {"аналитическое мышление", "аналитические способности",
     "аналитический склад ума", "анализ информации",
     "анализ данных", "системный анализ", "логическое мышление",
     "умение анализировать", "работа с данными",
     "обработка информации", "выявление закономерностей"},

    # 12. Решение проблем
    {"решение проблем", "решать проблемы", "поиск решений",
     "умение находить решения", "находчивость", "находчивый",
     "решение нестандартных задач", "нестандартное мышление",
     "критическое мышление", "устранение проблем",
     "поиск выхода из сложных ситуаций"},

    # 13. Коммуникации с клиентами
    {"работа с клиентами", "обслуживание клиентов",
     "клиентоориентированность", "клиентоориентированный",
     "клиентский сервис", "консультирование клиентов",
     "взаимодействие с заказчиками", "работа с заказчиками",
     "поддержка клиентов", "ведение клиентской базы"},

    # 14. Переговоры
    {"ведение переговоров", "переговоры", "навыки переговоров",
     "деловое общение", "деловая коммуникация",
     "заключение договоренностей", "убеждение",
     "аргументация", "навыки убеждения", "урегулирование конфликтов"},

    # 15. Продажи
    {"продажи", "навыки продаж", "активные продажи",
     "прямые продажи", "работа с возражениями",
     "привлечение клиентов", "поиск клиентов",
     "закрытие сделок", "выполнение плана продаж",
     "развитие клиентской базы", "увеличение продаж"},

    # 16. Документооборот
    {"документооборот", "работа с документами",
     "ведение документации", "оформление документов",
     "подготовка документов", "обработка документации",
     "архивирование документов", "делопроизводство",
     "ведение отчетности", "подготовка отчетов"},

    # 17. Программирование
    {"программирование", "программист", "разработка программ",
     "разработка по", "написание кода", "создание приложений",
     "разработка приложений", "разработка программного обеспечения",
     "software development", "coding"},

    # 18. Разработка сайтов
    {"веб-разработка", "web-разработка", "разработка сайтов",
     "создание сайтов", "frontend-разработка", "backend-разработка",
     "fullstack-разработка", "верстка сайтов",
     "разработка веб-приложений"},

    # 19. Базы данных
    {"базы данных", "работа с базами данных", "управление базами данных",
     "проектирование баз данных", "database", "sql",
     "postgresql", "mysql", "sqlite", "mongodb"},

    # 20. Тестирование
    {"тестирование", "тестирование по", "qa",
     "контроль качества", "проверка программного обеспечения",
     "поиск ошибок", "тестирование приложений",
     "ручное тестирование", "автоматизированное тестирование"},

    # 21. Работа с Excel
    {"excel", "microsoft excel", "электронные таблицы",
     "работа с таблицами", "сводные таблицы",
     "формулы excel", "анализ таблиц", "обработка таблиц"},

    # 22. Работа с презентациями
    {"создание презентаций", "подготовка презентаций",
     "работа с powerpoint", "powerpoint", "оформление презентаций",
     "визуализация информации", "публичное представление результатов"},

    # 23. Иностранные языки
    {"английский язык", "английский", "владение английским",
     "знание английского", "english",
     "немецкий язык", "немецкий", "французский язык",
     "французский", "испанский язык", "испанский"},

    # 24. Обучение и наставничество
    {"наставничество", "наставник", "обучение сотрудников",
     "адаптация сотрудников", "введение в должность",
     "передача знаний", "обучение персонала",
     "проведение инструктажей", "менторство"},

    # 25. Управление проектами
    {"управление проектами", "менеджмент проектов",
     "проектное управление", "координация проектов",
     "планирование проектов", "контроль сроков",
     "управление задачами", "ведение проектов",
     "project management", "project manager"},

    # 26. Гибкость и адаптивность
    {"адаптивность", "адаптивный", "гибкость",
     "гибкий подход", "быстрая адаптация",
     "адаптация к изменениям", "готовность к изменениям",
     "умение адаптироваться", "мобильность"},

    # 27. Креативность
    {"креативность", "креативный", "творческое мышление",
     "творческий подход", "генерация идей",
     "нестандартный подход", "разработка новых идей",
     "творческие способности"},

    # 28. Пунктуальность
    {"пунктуальность", "пунктуальный", "соблюдение сроков",
     "своевременное выполнение задач", "дисциплинированность",
     "дисциплинированный", "соблюдение дедлайнов"},

    # 29. Мотивация и целеустремленность
    {"целеустремленность", "целеустремленный",
     "мотивация", "мотивированный", "нацеленность на результат",
     "ориентация на результат", "результативность",
     "стремление достигать целей", "высокая работоспособность"},

    # 30. Конфликтология
    {"разрешение конфликтов", "урегулирование конфликтов",
     "управление конфликтами", "конфликтология",
     "умение решать конфликты", "дипломатичность",
     "тактичность", "умение находить компромисс"},

    # 31. Числа от 0 до 10
    {"0", "ноль", "нуль"},
    {"1", "один", "одна", "одно", "первый", "первая", "первое"},
    {"2", "два", "две", "второй", "вторая", "второе"},
    {"3", "три", "третий", "третья", "третье"},
    {"4", "четыре", "четвертый", "четвертая"},
    {"5", "пять", "пятый", "пятая"},
    {"6", "шесть", "шестой", "шестая"},
    {"7", "семь", "седьмой", "седьмая"},
    {"8", "восемь", "восьмой", "восьмая"},
    {"9", "девять", "девятый", "девятая"},
    {"10", "десять", "десятый", "десятая"},

    # 32. Десятки
    {"20", "двадцать"},
    {"30", "тридцать"},
    {"40", "сорок"},
    {"50", "пятьдесят"},
    {"60", "шестьдесят"},
    {"70", "семьдесят"},
    {"80", "восемьдесят"},
    {"90", "девяносто"},
    {"100", "сто"},

    # 33. Проценты
    {"%", "процент", "процента", "процентов"},

    # 34. Формат времени
    {"24/7", "круглосуточно", "круглые сутки"},

    # 35. Формат стажа
    {"1 год", "один год", "год"},
    {"2 года", "два года"},
    {"3 года", "три года"},
    {"4 года", "четыре года"},
    {"5 лет", "пять лет"},

    # 36. Количество
    {"1000", "тысяча", "тысячи", "тысяч"},
    {"1000000", "миллион", "миллиона", "миллионов"},
]


def expand_phrases(text: str) -> set[str]:
    norm = normalize(text)
    found = set()
    for group in SYNONYM_GROUPS:
        if any(normalize(phrase) in norm for phrase in group):
            found.update(normalize(phrase) for phrase in group)
    return found


def experience_years(text: str):
    text = normalize(text)
    patterns = [
        r"(?:опыт|стаж)[^\d]{0,25}(\d{1,2})\s*(?:\+?\s*)?(?:лет|года|год)",
        r"(\d{1,2})\s*(?:\+?\s*)?(?:лет|года|год)\s*(?:опыта|работы|стажа)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return int(match.group(1))
    return None


def required_experience(text: str):
    text = normalize(text)
    patterns = [
        r"(?:опыт|стаж)[^\d]{0,35}(?:от|не менее)\s*(\d{1,2})\s*(?:лет|года|год)",
        r"от\s*(\d{1,2})\s*(?:лет|года|год)\s*(?:опыта|работы|стажа)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return int(match.group(1))
    return None


def extract_requirements(vacancy: str) -> list[str]:
    """Извлекает содержательные фразы из описания вакансии."""
    text = str(vacancy or "")
    lines = [re.sub(r"^[\s•\-–*#]+", "", line).strip() for line in text.splitlines()]
    phrases = []
    for line in lines:
        if not line:
            continue
        # Разбиваем длинные строки по типичным разделителям.
        parts = re.split(r"[;\n•]", line)
        for part in parts:
            part = part.strip(" .,:;—-")
            if len(part) >= 3:
                phrases.append(part)
    if len(phrases) <= 1:
        phrases = re.findall(r"[a-zа-яё0-9+#. ]{3,}", normalize(text))
    stop = {
        "требования", "обязанности", "условия", "мы предлагаем",
        "будет преимуществом", "для кандидата", "опыт работы",
        "опыт", "работа", "работы", "умение", "знание",
    }
    cleaned = []
    for phrase in phrases:
        p = phrase.strip()
        if normalize(p) not in stop and normalize(p) not in {
            normalize(x) for x in cleaned
        }:
            cleaned.append(p)
    return cleaned[:20]


def requirement_match(requirement: str, resume: str) -> tuple[bool, str]:
    req = normalize(requirement)
    res = normalize(resume)

    # Полное совпадение фразы.
    if req and req in res:
        return True, "точная формулировка"

    # Совпадение нормальных форм слов (падежи, число, часть форм).
    req_lemmas = lemma_set(req)
    res_lemmas = lemma_set(res)
    meaningful = {w for w in req_lemmas if len(w) > 2}
    if meaningful and meaningful.issubset(res_lemmas):
        return True, "совпадение по нормальным формам слов"

    # Синонимы: считаем совпадением, только если фраза из группы
    # действительно обнаружена в тексте резюме.
    req_expanded = expand_phrases(req)
    res_expanded = expand_phrases(res)
    if req_expanded and res_expanded and req_expanded.intersection(res_expanded):
        return True, "близкая формулировка / синоним"

    # Для коротких словосочетаний допускаем пересечение лемм,
    # но не засчитываем одно случайное общее слово.
    if len(meaningful) >= 2 and len(meaningful.intersection(res_lemmas)) >= 2:
        return True, "частичное совпадение по словам"

    return False, ""


def basic_analysis(resume: str, vacancy: str) -> dict[str, Any]:
    requirements = extract_requirements(vacancy)
    matched, missing = [], []
    explanations = []
    for req in requirements:
        ok, reason = requirement_match(req, resume)
        if ok:
            matched.append(req)
            explanations.append(f"{req} — {reason}")
        else:
            missing.append(req)

    candidate_years = experience_years(resume)
    needed_years = required_experience(vacancy)
    experience_note = "Опыт не удалось определить автоматически."
    if candidate_years is not None and needed_years is not None:
        if candidate_years >= needed_years:
            matched.append(f"Опыт от {needed_years} лет")
            explanations.append(
                f"Опыт: {candidate_years} лет при требовании от {needed_years} лет."
            )
            experience_note = f"{candidate_years} лет — соответствует требованию от {needed_years} лет."
        else:
            missing.append(f"Опыт от {needed_years} лет")
            experience_note = f"{candidate_years} лет — меньше требуемых {needed_years} лет."
    elif candidate_years is not None:
        experience_note = f"В резюме найден опыт: {candidate_years} лет."

    total = len(matched) + len(missing)
    percent = round(len(matched) * 100 / total) if total else 0
    skills_catalog = [
        "python", "java", "javascript", "sql", "excel", "power bi",
        "tableau", "git", "docker", "linux", "streamlit", "pandas",
        "numpy", "машинное обучение", "анализ данных", "английский",
        "разработка", "тестирование", "1с", "c++", "c#",
    ]
    resume_norm = normalize(resume)
    found_skills = [s for s in skills_catalog if normalize(s) in resume_norm]

    return {
        "summary": (
            f"Найдено подтверждений: {len(matched)} из {total}. "
            "Оценка ориентировочная и требует проверки рекрутером."
        ),
        "matched": matched,
        "missing": missing,
        "percent": percent,
        "skills": found_skills,
        "experience": experience_note,
        "education": "Проверьте образование вручную по резюме.",
        "advice": (
            "На собеседовании уточните неподтверждённые требования: "
            + (", ".join(missing[:5]) if missing else "существенных пробелов не найдено")
        ),
        "explanations": explanations,
    }


def ai_analysis(resume: str, vacancy: str, key: str) -> dict[str, Any]:
    from openai import OpenAI
    client = OpenAI(api_key=key)
    prompt = f"""
Сопоставь резюме с вакансией по смыслу, а не только по одинаковым словам.
Учитывай синонимы, близкие компетенции, падежи, число и формы слов.
Не объявляй навыки доказанными только по общим личным качествам:
например, дружелюбие может быть косвенным признаком общения, но не
доказывает профессиональную коммуникабельность без контекста.
Сравни опыт в годах, если он указан. Не выдумывай факты.
Не учитывай возраст, пол, национальность, фотографию и другие
защищённые или не относящиеся к работе характеристики.
Не принимай решение о найме или отказе.
Верни только JSON с полями:
summary (строка), matched (массив строк), missing (массив строк),
percent (целое 0-100), skills (массив строк), experience (строка),
education (строка), advice (строка), explanations (массив строк).
ВАКАНСИЯ:
{vacancy[:10000]}
РЕЗЮМЕ:
{resume[:16000]}
"""
    response = client.responses.create(model="gpt-4.1-mini", input=prompt)
    raw = response.output_text.strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("AI вернул результат не в формате объекта JSON.")
    for field in ("matched", "missing", "skills", "explanations"):
        if not isinstance(data.get(field), list):
            data[field] = []
    data["percent"] = max(0, min(100, int(data.get("percent", 0))))
    for field in ("summary", "experience", "education", "advice"):
        data[field] = str(data.get(field, ""))
    return data


def show_analysis(result: dict, mode: str, candidate: dict, vacancy: dict):
    st.divider()
    st.subheader("Результат анализа")
    st.caption(mode)
    c1, c2, c3 = st.columns(3)
    c1.metric("Соответствие", f"{result.get('percent', 0)}%")
    c2.metric("Подтверждено", len(result.get("matched", [])))
    c3.metric("Не подтверждено", len(result.get("missing", [])))
    st.progress(result.get("percent", 0) / 100)
    st.info(result.get("summary", ""))
    left, right = st.columns(2)
    with left:
        st.markdown("#### ✅ Подтверждённые требования")
        matched = result.get("matched", [])
        st.write("\n".join(f"• {x}" for x in matched) if matched else "Не найдены")
    with right:
        st.markdown("#### ⚠️ Требует уточнения")
        missing = result.get("missing", [])
        st.write("\n".join(f"• {x}" for x in missing) if missing else "Не найдено")
    explanations = result.get("explanations", [])
    if explanations:
        st.markdown("#### Почему засчитано")
        for item in explanations:
            st.write(f"• {item}")
    st.markdown("#### Дополнительная информация")
    st.write("**Навыки:**", ", ".join(result.get("skills", [])) or "Не обнаружены")
    st.write("**Опыт:**", result.get("experience", ""))
    st.write("**Образование:**", result.get("education", ""))
    st.write("**Рекомендация:**", result.get("advice", ""))

    # Безопасно формируем отчёт: все объекты заранее проверены как словари.
    report = {
        "candidate": str(candidate.get("name", "Не указано")),
        "vacancy": str(vacancy.get("title", "Не указана")),
        "analysis": result,
        "mode": mode,
    }
    st.download_button(
        "⬇️ Скачать отчёт JSON",
        json.dumps(report, ensure_ascii=False, indent=2),
        file_name="hr_assistant_report.json",
        mime="application/json",
        key=f"report_{candidate.get('id', 'candidate')}_{vacancy.get('id', 'vacancy')}",
    )


# -----------------------------
# Интерфейс
# -----------------------------
st.title("🤖 HR Assistant")
role = st.radio("Выберите, кто вы:", ["Работодатель", "Соискатель"], horizontal=True)

with st.sidebar:
    st.header("Настройки")
    api_key = st.text_input("OpenAI API-ключ (необязательно)", type="password")
    st.caption(
        "Без ключа работают базовая морфология (если установлена) "
        "и встроенный словарь синонимов. С ключом доступен AI-анализ."
    )

if role == "Соискатель":
    st.header("👤 Кабинет соискателя")
    st.write("Заполните анкету, сохраните резюме и откликайтесь на вакансии.")

    with st.form("candidate_form", clear_on_submit=False):
        name = st.text_input("Ваше имя")
        skills = st.text_area("Ваши навыки", height=100)
        experience = st.text_area("Ваш опыт работы", height=120)
        resume_file = st.file_uploader("Загрузить резюме (PDF)", type=["pdf"])
        submitted = st.form_submit_button("💾 Сохранить резюме", use_container_width=True)

    if submitted:
        if not name.strip():
            st.error("Введите ваше имя.")
        else:
            resume_pdf = ""
            pdf_bytes = None
            filename = None
            if resume_file is not None:
                try:
                    pdf_bytes = resume_file.getvalue()
                    resume_pdf = pdf_text(pdf_bytes)
                    filename = resume_file.name
                except Exception as exc:
                    st.error(f"Не удалось прочитать PDF: {exc}")
                    st.stop()
            full_resume = (
                f"Имя: {name.strip()}\n"
                f"Навыки: {skills}\n"
                f"Опыт работы: {experience}\n"
                f"Текст резюме:\n{resume_pdf}"
            )
            candidate_id = st.session_state.get("active_candidate_id")
            existing_index = next(
                (i for i, c in enumerate(st.session_state.candidates)
                 if isinstance(c, dict) and c.get("id") == candidate_id),
                None,
            )
            candidate = {
                "id": candidate_id or str(uuid.uuid4()),
                "name": name.strip(),
                "skills": skills,
                "experience": experience,
                "resume": full_resume,
                "pdf": pdf_bytes,
                "filename": filename,
            }
            if existing_index is None:
                st.session_state.candidates.append(candidate)
            else:
                st.session_state.candidates[existing_index] = candidate
            st.session_state.active_candidate_id = candidate["id"]
            st.success("Резюме сохранено!")

    active_id = st.session_state.get("active_candidate_id")
    current_candidate = next(
        (c for c in st.session_state.candidates
         if isinstance(c, dict) and c.get("id") == active_id),
        None,
    )
    if current_candidate:
        st.divider()
        st.subheader("Отклик на вакансию")
        valid_vacancies = [
            v for v in st.session_state.vacancies
            if isinstance(v, dict) and v.get("id") and v.get("title")
        ]
        if not valid_vacancies:
            st.info("Пока нет опубликованных вакансий. Зайдите позже.")
        else:
            vacancy_ids = [v["id"] for v in valid_vacancies]
            chosen_id = st.selectbox(
                "Выберите вакансию",
                vacancy_ids,
                format_func=lambda vid: next(
                    v["title"] for v in valid_vacancies if v["id"] == vid
                ),
            )
            if st.button("📨 Откликнуться", type="primary", use_container_width=True):
                duplicate = any(
                    isinstance(a, dict)
                    and a.get("candidate_id") == current_candidate["id"]
                    and a.get("vacancy_id") == chosen_id
                    for a in st.session_state.applications
                )
                if duplicate:
                    st.warning("Вы уже откликались на эту вакансию.")
                else:
                    st.session_state.applications.append({
                        "id": str(uuid.uuid4()),
                        "candidate_id": current_candidate["id"],
                        "vacancy_id": chosen_id,
                    })
                    st.success("Отклик отправлен работодателю!")
        my_apps = [
            a for a in st.session_state.applications
            if isinstance(a, dict) and a.get("candidate_id") == current_candidate["id"]
        ]
        st.subheader("Мои отклики")
        if not my_apps:
            st.caption("Вы пока не откликались на вакансии.")
        for app in my_apps:
            v = next(
                (v for v in valid_vacancies if v.get("id") == app.get("vacancy_id")),
                None,
            )
            if v:
                st.write(f"• {v['title']}")
    else:
        st.info("Сначала заполните анкету и нажмите «Сохранить резюме».")

    st.caption("Данные демонстрационной версии хранятся только в текущей сессии.")

else:
    st.header("🏢 Кабинет работодателя")
    st.write("Создавайте вакансии, просматривайте отклики и анализируйте резюме.")

    st.subheader("1. Добавить вакансию")
    with st.form("vacancy_form", clear_on_submit=True):
        job = st.text_input("Название вакансии")
        vacancy_text = st.text_area("Требования и описание вакансии", height=160)
        add_vacancy = st.form_submit_button("➕ Добавить вакансию", use_container_width=True)
    if add_vacancy:
        if not job.strip() or not vacancy_text.strip():
            st.error("Заполните название и описание вакансии.")
        else:
            st.session_state.vacancies.append({
                "id": str(uuid.uuid4()),
                "title": job.strip(),
                "description": vacancy_text.strip(),
            })
            st.success("Вакансия добавлена!")

    st.divider()
    st.subheader("2. Ваши вакансии")
    valid_vacancies = [
        v for v in st.session_state.vacancies
        if isinstance(v, dict) and v.get("id") and v.get("title")
    ]
    if not valid_vacancies:
        st.info("Пока вакансий нет.")
    else:
        for vacancy in valid_vacancies:
            with st.expander(f"📌 {vacancy['title']}"):
                st.write(vacancy.get("description", ""))

    st.divider()
    st.subheader("3. Отклики соискателей")
    valid_candidates = [
        c for c in st.session_state.candidates
        if isinstance(c, dict) and c.get("id") and c.get("name")
    ]
    if not valid_candidates:
        st.info("Пока нет сохранённых резюме.")
    else:
        if valid_vacancies:
            selected_vacancy_id = st.selectbox(
                "Выберите вакансию, отклики на которую хотите посмотреть",
                [v["id"] for v in valid_vacancies],
                format_func=lambda vid: next(
                    v["title"] for v in valid_vacancies if v["id"] == vid
                ),
                key="employer_vacancy_select",
            )
            relevant_apps = [
                a for a in st.session_state.applications
                if isinstance(a, dict) and a.get("vacancy_id") == selected_vacancy_id
            ]
            candidate_by_id = {c["id"]: c for c in valid_candidates}
            applicants = [
                candidate_by_id[a["candidate_id"]]
                for a in relevant_apps
                if a.get("candidate_id") in candidate_by_id
            ]
            if applicants:
                selected_candidate_id = st.selectbox(
                    "Выберите соискателя",
                    [c["id"] for c in applicants],
                    format_func=lambda cid: next(
                        c["name"] for c in applicants if c["id"] == cid
                    ),
                )
                candidate = next(c for c in applicants if c["id"] == selected_candidate_id)
            else:
                st.info("На эту вакансию пока нет откликов.")
                candidate = None
        else:
            st.info("Сначала добавьте вакансию.")
            candidate = None

        # Отдельный просмотр всех анкет, в том числе без отклика.
        with st.expander("Показать всю базу резюме"):
            if valid_candidates:
                all_candidate_id = st.selectbox(
                    "Кандидат из общей базы",
                    [c["id"] for c in valid_candidates],
                    format_func=lambda cid: next(
                        c["name"] for c in valid_candidates if c["id"] == cid
                    ),
                    key="all_candidates_select",
                )
                candidate = next(c for c in valid_candidates if c["id"] == all_candidate_id)

        if candidate:
            st.markdown("#### Информация о кандидате")
            st.write("**Имя:**", candidate.get("name", ""))
            st.write("**Навыки:**", candidate.get("skills", ""))
            st.write("**Опыт работы:**", candidate.get("experience", ""))
            if candidate.get("pdf"):
                st.download_button(
                    "⬇️ Скачать резюме PDF",
                    candidate["pdf"],
                    file_name=candidate.get("filename") or "resume.pdf",
                    mime="application/pdf",
                    key=f"pdf_{candidate['id']}",
                )

            st.divider()
            st.subheader("4. Анализ кандидата")
            if not valid_vacancies:
                st.warning("Сначала добавьте вакансию.")
            else:
                analysis_vacancy_id = st.selectbox(
                    "С какой вакансией сравнить резюме?",
                    [v["id"] for v in valid_vacancies],
                    format_func=lambda vid: next(
                        v["title"] for v in valid_vacancies if v["id"] == vid
                    ),
                    key="analysis_vacancy_select",
                )
                selected_vacancy = next(
                    v for v in valid_vacancies if v["id"] == analysis_vacancy_id
                )
                if st.button("🔍 Проанализировать резюме", type="primary", use_container_width=True):
                    with st.spinner("Анализируем навыки, формы слов и синонимы..."):
                        try:
                            if api_key.strip():
                                result = ai_analysis(
                                    str(candidate.get("resume", "")),
                                    str(selected_vacancy.get("description", "")),
                                    api_key.strip(),
                                )
                                mode = "AI-анализ с учётом смысла и синонимов"
                            else:
                                result = basic_analysis(
                                    str(candidate.get("resume", "")),
                                    str(selected_vacancy.get("description", "")),
                                )
                                mode = "Базовый анализ: морфология и словарь синонимов"
                        except Exception as exc:
                            st.warning(f"AI-анализ не сработал: {exc}. Используем базовый режим.")
                            result = basic_analysis(
                                str(candidate.get("resume", "")),
                                str(selected_vacancy.get("description", "")),
                            )
                            mode = "Базовый анализ: морфология и словарь синонимов"
                    show_analysis(result, mode, candidate, selected_vacancy)

st.divider()
st.caption(
    "HR Assistant — учебный прототип. Процент соответствия ориентировочный. "
    "Результаты проверяет рекрутер; программа не принимает решения о найме."
)
