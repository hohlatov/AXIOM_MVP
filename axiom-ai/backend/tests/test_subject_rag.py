"""Textbook RAG: topic-gated retrieval, section aliases, strict free-question threshold, citations and the shipped index."""
import json
from pathlib import Path

import numpy as np

from app.pedagogy_rag import DEFAULT_MODEL, _source_hash
from app.subject_rag import SubjectRAG

DATA = Path(__file__).resolve().parents[1] / 'data' / 'rag'
SOURCES = Path(__file__).resolve().parents[2] / 'rag' / 'sources'


class FakeEmbedder:
    """Три направления: окружность, площади, уравнения."""

    def encode(self, sentences, **kwargs):
        rows = []
        for text in sentences:
            t = text.lower()
            rows.append([1.0, 0.0, 0.0] if 'окружн' in t or 'вписан' in t else [0.0, 1.0, 0.0] if 'площад' in t else [0.0, 0.0, 1.0] if 'уравнен' in t else [0.6, 0.6, 0.53])
        rows = np.asarray(rows, dtype=np.float32)
        return rows / np.linalg.norm(rows, axis=1, keepdims=True)


def card(cid, title, text, skills, section='§ 1'):
    return dict(chunk_id=cid, role='subject', title=title, text=text, skill_ids=skills, review_status='approved',
                source=dict(source_id='book', title='Элементарная геометрия', author='А. П. Киселёв', section=section, page_start=7, page_end=8, license='CC0 1.0', url='u'))


def make(tmp_path):
    cards = [card('circle', 'Окружность · Вписанные углы', 'Вписанный угол измеряется половиной дуги.', ['10.4.2'], '§ 131'),
             card('area', 'Площади', 'Площадь трапеции равна произведению полусуммы оснований на высоту.', ['10.3.3'], '§ 252'),
             card('eq', 'Уравнения', 'Квадратное уравнение решают по формуле корней.', ['3.2.1'], '§ 210')]
    (tmp_path / 'subject.jsonl').write_text(''.join(json.dumps(c, ensure_ascii=False) + '\n' for c in cards), encoding='utf-8')
    rag = SubjectRAG(tmp_path, model_name='fake', embedder=FakeEmbedder()); rag.build_index()
    return rag


def test_search_is_limited_to_the_students_topic(tmp_path):
    rag = make(tmp_path)
    assert [c['chunk_id'] for c in rag.search_topic('почему вписанный угол равен половине дуги', '10.4.2')] == ['circle']
    # Тема площадей: фрагмент про окружность не подмешивается, даже если вопрос про неё, — остаётся весь раздел геометрии.
    assert {c['chunk_id'] for c in rag.search_topic('вписанный угол', '10.3.3', top_k=5)} == {'area'}
    assert rag.search_topic('уравнение', '5.1.1') == []


def test_section_aliases_and_free_questions(tmp_path):
    rag = make(tmp_path)
    assert {c['chunk_id'] for c in rag.search_topic('окружность', '20.1.1', top_k=5)} == {'circle', 'area'}
    assert [c['chunk_id'] for c in rag.search_topic('вписанный угол', None)] == ['circle']
    assert rag.search_topic('привет, как дела', None) == []


def test_citation_and_context_format(tmp_path):
    rag = make(tmp_path)
    found = rag.search_topic('вписанный угол', '10.4.2')
    assert SubjectRAG.source_title(found[0]) == 'Киселёв. Элементарная геометрия, § 131, с. 7'
    assert 'ФРАГМЕНТ УЧЕБНИКА (Киселёв. Элементарная геометрия, § 131, с. 7' in SubjectRAG.format_cards(found)
    shen = dict(source=dict(author='А. Шень', title='Геометрия в задачах', section='разд. 21, задачи 470–472', page_start=116, page_end=117))
    assert SubjectRAG.source_title(shen) == 'Шень. Геометрия в задачах, разд. 21, задачи 470–472, с. 116'
    web = dict(source=dict(author='B. Illowsky, S. Dean et al. (OpenStax)', short_author='OpenStax', title='Statistics', section='2.5 Measures of the Center of the Data'))
    assert SubjectRAG.source_title(web) == 'OpenStax. Statistics, 2.5 Measures of the Center of the Data'


def test_shipped_index_is_current_and_well_formed():
    rag = SubjectRAG(DATA)
    manifest = json.loads((DATA / 'subject_index.json').read_text())
    assert manifest['model'] == DEFAULT_MODEL and manifest['source_hash'] == _source_hash(DATA / 'subject.jsonl', DEFAULT_MODEL)
    cards = rag._load_cards(); emb = np.load(DATA / 'subject_embeddings.npy')
    assert emb.shape == (len(cards), manifest['dimensions']) and np.allclose(np.linalg.norm(emb, axis=1), 1, atol=1e-4)
    for c in cards:
        s = c['source']
        assert c['role'] == 'subject' and s['license'] and s['url'] and c['skill_ids']
        assert 'page_start' not in s or s['page_start'] <= s['page_end']      # у веб-учебника OpenStax страниц нет
        assert c['text'].count('$') % 2 == 0 and '\\ref' not in c['text'] and '\\label' not in c['text']


def test_shipped_index_covers_oge_topics_from_all_books():
    cards = SubjectRAG(DATA)._load_cards()
    by_source = {}
    for c in cards: by_source.setdefault(c['source']['source_id'], []).append(c)
    # AXIOM: из советских учебников в индексе только Киселёв 1912 (общественное достояние); книги, по которым разрешение
    # правообладателей ещё не получено, вырезаны из индекса при синхронизации (см. test_sources_pending_permission_are_not_indexed)
    assert set(by_source) == {'kiselev-geometry-arxiv-1806.06942', 'kiselev-algebra-1928-archive', 'shen-geometry-2020-hal', 'openstax-statistics',
                              'kiselev-arithmetic-1912'}
    topics = {'.'.join(s.split('.')[:2]) for c in cards for s in c['skill_ids']}
    for topic in ('1.4', '1.5', '1.6', '2.1', '2.2', '2.3', '3.1', '3.2', '3.3', '4.1', '4.2', '5.1', '5.2', '5.3', '5.4', '6.2', '6.3',
                  '9.1', '9.2', '9.3', '10.1', '10.2', '10.3', '10.4', '10.5'):
        assert topic in topics, topic
    # статистику и вероятность покрывает OpenStax, геометрию — оба геометрических учебника
    assert {s for c in by_source['openstax-statistics'] for s in c['skill_ids']} <= {'9.1.1', '9.2.1', '9.2.2', '9.3.1', '9.3.2'}
    assert all(c.get('language') == 'en' for c in by_source['openstax-statistics'])
    assert all(s.startswith(('10.', '1.1.4')) for c in by_source['shen-geometry-2020-hal'] for s in c['skill_ids'])
    edits = [c for c in by_source['kiselev-algebra-1928-archive'] if '(Ред.:' in c['text']]
    assert len(edits) == 5 and all('опечатка' in c['text'] or 'дефект печати' in c['text'] for c in edits)
    assert sum('(Ред.:' in c['text'] for c in by_source['shen-geometry-2020-hal']) == 1
    assert not any(marker in c['text'] for c in cards for marker in ('[Таблица пропущена]', '[Схема вычисления пропущена]', '[Нет текста учебника]', '[Упражнения пропущены]'))
    # Киселёв 1912 — на русском, задачи на смеси и сплавы
    assert all(c.get('language') == 'ru' for c in by_source['kiselev-arithmetic-1912'])
    assert {'7.3.1', '12.1.3'} <= {s for c in by_source['kiselev-arithmetic-1912'] for s in c['skill_ids']}


def test_every_source_has_a_rights_passport():
    """Каждый источник в индексе описан паспортом в rag/sources. Либо открытая лицензия (без NC/ND) и публикация разрешена,
    либо охраняемый текст с явным статусом прав: правообладатели названы, разрешение запрашивается или получено."""
    passports = {}
    for path in SOURCES.glob('*.json'):
        data = json.loads(path.read_text(encoding='utf-8'))
        if data.get('rag_role') == 'subject': passports[data['source_id']] = data
    for c in SubjectRAG(DATA)._load_cards():
        s = c['source']; passport = passports[s['source_id']]
        assert s['url'] == passport['url'] or s['url'].startswith(passport.get('section_url_prefix', '\0'))
        assert s['license'].startswith(passport['license'].split(' (')[0])
        if 'permission_status' in passport:
            assert passport['permission_status'] in ('pending', 'granted') and passport['rights_holders']
            # пока разрешение не получено, паспорт не может объявлять текст свободным для публикации
            assert passport['public_distribution'] is (passport['permission_status'] == 'granted')
        else:
            assert passport['public_distribution'] is True
            assert not any(x in s['license'] for x in ('-NC', '-ND', 'NonCommercial'))


def test_sources_pending_permission_are_listed():
    """Список книг, по которым ещё нет разрешения правообладателей: тест падает, если такая книга появилась или исчезла незаметно."""
    pending = sorted(json.loads(p.read_text(encoding='utf-8'))['source_id'] for p in SOURCES.glob('*.json')
                     if json.loads(p.read_text(encoding='utf-8')).get('permission_status') == 'pending')
    assert pending == ['barybin-algebra-methods-1965', 'izbrannye-voprosy-9-1979', 'kiselev-arithmetic-1938', 'makarychev-algebra6-1985',
                       'makarychev-algebra8-1981', 'pogorelov-geometry-1982', 'tumanov-search-1969']


def test_sources_pending_permission_are_not_indexed():
    """AXIOM: репетитор не цитирует ученикам книги, по которым разрешение правообладателей не получено (permission_status != granted)."""
    blocked = {d['source_id'] for d in (json.loads(p.read_text(encoding='utf-8')) for p in SOURCES.glob('*.json'))
               if 'permission_status' in d and d['permission_status'] != 'granted'}
    assert blocked
    lines = [json.loads(line) for line in (DATA / 'subject.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    assert not [c['chunk_id'] for c in lines if c['source']['source_id'] in blocked]
