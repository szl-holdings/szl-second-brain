# SPDX-License-Identifier: Apache-2.0
"""Exercise corpus admission, retained generations and real HTTP serialization."""
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from second_brain import hybrid, retrieve
from second_brain.corpus import CorpusIntegrityError, load_corpus
from second_brain.hybrid import HybridSecondBrain
from second_brain.retrieve import SecondBrainIndex
from second_brain.web import app

FIELDS = ("id", "title", "source", "sourceId", "text")
SURROGATES = ("\ud800", "\udfff")


def row(**changes):
    value = {"id": "unicode-node", "title": "Quartz evidence", "source": "public-reference",
             "sourceId": "reference-id", "text": "Quartz retrieval evidence for a synthetic corpus."}
    value.update(changes)
    try:
        content = value["text"].encode("utf-8")
    except UnicodeEncodeError:
        # Intentionally invalid text must reach admission without the fixture failing.
        content = b"invalid surrogate fixture"
    value["sha256"] = hashlib.sha256(content).hexdigest()
    return value


def write(path, values, *, escaped=True, delimiter="\n", trailing=True):
    body = delimiter.join(json.dumps(value, ensure_ascii=escaped) for value in values)
    path.write_bytes((body + (delimiter if trailing else "")).encode("utf-8"))


def served_index(monkeypatch, index):
    monkeypatch.setattr(retrieve, "_INDEX", index)
    monkeypatch.setattr(hybrid, "_DEFAULT_HYBRID", HybridSecondBrain(index))


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("surrogate", SURROGATES)
def test_surrogates_raise_controlled_integrity_error_before_admission(tmp_path, field, surrogate):
    path = tmp_path / "corpus.jsonl"
    write(path, [row(**{field: "prefix" + surrogate + "suffix"})])
    with pytest.raises(CorpusIntegrityError):
        load_corpus(path)


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("surrogate", SURROGATES)
def test_initial_invalid_generation_stays_unavailable_http(tmp_path, monkeypatch, field, surrogate):
    path = tmp_path / "corpus.jsonl"
    write(path, [row(**{field: "prefix" + surrogate + "suffix"})])
    index = SecondBrainIndex(path)
    assert index.built is False
    assert index.stats()["admission_state"] == "UNAVAILABLE"
    assert index.load_error == "CorpusIntegrityError"
    served_index(monkeypatch, index)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/query", params={"q": "quartz"})
    assert response.status_code == 503
    assert response.json()["retrieve"]["handles"] == []


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("surrogate", SURROGATES)
def test_rejected_reload_preserves_previous_generation_and_http(tmp_path, monkeypatch, field, surrogate):
    path = tmp_path / "corpus.jsonl"
    write(path, [row()])
    index = SecondBrainIndex(path)
    served_index(monkeypatch, index)
    with TestClient(app, raise_server_exceptions=False) as client:
        before = client.get("/api/v1/query", params={"q": "quartz"})
        assert before.status_code == 200
        before = before.json()["retrieve"]
        assert before["handles"]
        write(path, [row(**{field: "prefix" + surrogate + "suffix"})])
        assert index.reload() is False
        assert index.built is True
        assert index.stats()["admission_state"] == "ACTIVE_PREVIOUS_RELOAD_REJECTED"
        assert index.last_reload_error == "CorpusIntegrityError"
        after = client.get("/api/v1/query", params={"q": "quartz"})
        console = client.get("/", params={"q": "quartz"})
    assert after.status_code == console.status_code == 200
    assert after.json()["retrieve"]["generation_sha256"] == before["generation_sha256"]
    assert after.json()["retrieve"]["handles"] == before["handles"]
    assert "unicode-node" in console.text


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("separator", ("\u0085", "\u2028", "\u2029"))
def test_literal_unicode_line_characters_inside_json_strings_survive(tmp_path, field, separator):
    path = tmp_path / "corpus.jsonl"
    value = row(**{field: "prefix" + separator + "suffix"})
    write(path, [value, row(id="second-node")], escaped=False)
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    corpus = load_corpus(path, checksum)
    assert len(corpus.rows) == 2
    attribute = {"id": "node_id", "sourceId": "source_id"}.get(field, field)
    assert getattr(corpus.rows[0], attribute) == value[field]
    assert corpus.file_sha256 == checksum
    assert corpus.rows[0].sha256 == value["sha256"]


@pytest.mark.parametrize("field", FIELDS)
def test_valid_escaped_astral_pair_and_combining_unicode_preserved(tmp_path, field):
    path = tmp_path / "corpus.jsonl"
    value = row(**{field: "Quartz 😀 e\u0301 漢字"})
    write(path, [value])
    corpus = load_corpus(path)
    attribute = {"id": "node_id", "sourceId": "source_id"}.get(field, field)
    assert getattr(corpus.rows[0], attribute) == value[field]


@pytest.mark.parametrize("delimiter", ("\n", "\r\n"))
@pytest.mark.parametrize("trailing", (False, True))
@pytest.mark.parametrize("source_id", (None, "", "absent"))
def test_jsonl_delimiters_and_optional_source_id_preserved(tmp_path, delimiter, trailing, source_id):
    path = tmp_path / "corpus.jsonl"
    value = row(sourceId=source_id)
    if source_id == "absent":
        del value["sourceId"]
    write(path, [value, row(id="second-node")], delimiter=delimiter, trailing=trailing)
    corpus = load_corpus(path)
    assert len(corpus.rows) == 2
    assert corpus.rows[0].source_id == (None if source_id == "absent" else source_id)
    assert corpus.file_sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize("separator", ("\r", "\v", "\f", "\u0085", "\u2028", "\u2029"))
def test_non_lf_record_boundaries_are_not_jsonl_delimiters(tmp_path, separator):
    path = tmp_path / "corpus.jsonl"
    write(path, [row(), row(id="second-node")], delimiter=separator, trailing=False)
    with pytest.raises(CorpusIntegrityError):
        load_corpus(path)
