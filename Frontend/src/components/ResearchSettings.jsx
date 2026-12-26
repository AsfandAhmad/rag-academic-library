import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { getResearchOptions, getResearchSettings, saveResearchSettings } from "../apis/axios";
import "./ResearchSettings.css";

const TOPIC_LIMIT = 200;
const CONDITIONS_LIMIT = 1000;

const STRICTNESS = [
  ["relaxed", "Relaxed", "Accepts passages that are only loosely related."],
  ["balanced", "Balanced", "Uses passages that clearly relate to your question."],
  ["strict", "Strict", "Uses only very close matches, so it says “not found” more often."],
];
const LENGTHS = [
  ["short", "Short", "Two or three sentences."],
  ["medium", "Medium", "One or two paragraphs."],
  ["long", "Long", "A detailed answer of several paragraphs."],
];

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const subjectKey = (text) => (text || "").trim().replace(/\s+/g, " ").toLowerCase();

function toggled(list, item, order) {
  const next = list.includes(item) ? list.filter((x) => x !== item) : [...list, item];
  return order.filter((x) => next.includes(x));
}

// Deleted documents and unused subjects can linger in saved settings; there is no checkbox to show them with.
function withoutMissing(settings, options) {
  return {
    ...settings,
    doc_ids: options.documents.map((d) => d.id).filter((id) => settings.doc_ids.includes(id)),
    subjects: options.subjects.filter((s) => settings.subjects.some((x) => subjectKey(x) === subjectKey(s))),
  };
}

function RadioGroup({ name, legend, hint, choices, value, onChange }) {
  return (
    <fieldset className="rs-group">
      <legend className="rs-legend">{legend}</legend>
      <p className="rs-hint">{hint}</p>
      {choices.map(([id, label, note]) => (
        <label key={id} className="rs-choice">
          <input
            type="radio"
            name={name}
            value={id}
            checked={value === id}
            onChange={() => onChange(id)}
            aria-describedby={`${name}-${id}`}
          />
          <span>
            <span className="rs-choice-label">{label}</span>
            <span className="rs-note" id={`${name}-${id}`}>{note}</span>
          </span>
        </label>
      ))}
    </fieldset>
  );
}

export default function ResearchSettings() {
  const [options, setOptions] = useState(null);
  const [form, setForm] = useState(null);
  const [saved, setSaved] = useState(null);
  const [missing, setMissing] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState(null);
  const latestLoad = useRef(0);

  const load = async () => {
    const run = ++latestLoad.current;
    setLoadFailed(false);
    setForm(null);
    try {
      const [settings, choices] = await Promise.all([getResearchSettings(), getResearchOptions()]);
      if (run !== latestLoad.current) return;
      const usable = withoutMissing(settings.data, choices.data);
      setOptions(choices.data);
      setSaved(usable);
      setForm(usable);
      setMissing(
        usable.doc_ids.length < settings.data.doc_ids.length ||
          usable.subjects.length < settings.data.subjects.length
      );
    } catch {
      if (run === latestLoad.current) setLoadFailed(true);
    }
  };

  useEffect(() => {
    load();
    return () => {
      latestLoad.current += 1;
    };
  }, []);

  const change = (patch) => {
    setForm((current) => ({ ...current, ...patch }));
    setStatus(null);
  };

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setStatus(null);
    try {
      const { data } = await saveResearchSettings(form);
      const usable = withoutMissing(data, options);
      setSaved(usable);
      setForm(usable);
      setMissing(false);
      setStatus({ ok: true, text: "Saved. Your next question will use these settings." });
    } catch (error) {
      const detail = error.response?.data?.detail;
      setStatus({
        ok: false,
        text: typeof detail === "string" ? detail : "Your settings were not saved. Please try again.",
      });
    } finally {
      setSaving(false);
    }
  };

  let body;
  if (loadFailed) {
    body = (
      <div role="alert">
        <p className="rs-error">Your research settings could not be loaded.</p>
        <button type="button" className="rs-button" onClick={load}>Try again</button>
      </div>
    );
  } else if (!form) {
    body = <p role="status">Loading your research settings…</p>;
  } else if (options.documents.length === 0) {
    body = (
      <div>
        <p>You have no documents yet. Upload a PDF first, then choose what Ustad Kamil should read.</p>
        <Link className="rs-button" to="/upload">Upload a PDF</Link>
      </div>
    );
  } else {
    const { documents, subjects } = options;
    const chosenSubjects = form.subjects.map(subjectKey);
    const searched = documents.filter(
      (d) =>
        (!form.doc_ids.length || form.doc_ids.includes(d.id)) &&
        (!chosenSubjects.length || chosenSubjects.includes(subjectKey(d.category)))
    ).length;
    const dirty = missing || !same(form, saved);

    body = (
      <form onSubmit={save}>
        <fieldset className="rs-group">
          <legend className="rs-legend">Documents</legend>
          <p className="rs-hint">Tick the ones to search. Leave all unticked to search every document.</p>
          <div className="rs-list">
            {documents.map((d) => (
              <label key={d.id} className="rs-choice">
                <input
                  type="checkbox"
                  checked={form.doc_ids.includes(d.id)}
                  onChange={() => change({ doc_ids: toggled(form.doc_ids, d.id, documents.map((x) => x.id)) })}
                />
                <span className="rs-choice-label">{d.filename}</span>
              </label>
            ))}
          </div>
        </fieldset>

        {subjects.length > 0 && (
          <fieldset className="rs-group">
            <legend className="rs-legend">Subjects</legend>
            <p className="rs-hint">Leave all unticked to include every subject.</p>
            <div className="rs-row">
              {subjects.map((s) => (
                <label key={s} className="rs-choice">
                  <input
                    type="checkbox"
                    checked={form.subjects.includes(s)}
                    onChange={() => change({ subjects: toggled(form.subjects, s, subjects) })}
                  />
                  <span className="rs-choice-label">{s}</span>
                </label>
              ))}
            </div>
          </fieldset>
        )}

        {missing && (
          <p className="rs-error">
            Some documents or subjects you had chosen are no longer in your library. Check your choices and save again.
          </p>
        )}
        <p className={searched ? "rs-count" : "rs-error"} role="status">
          {searched
            ? `With these choices, ${searched} of ${documents.length} documents will be searched.`
            : "No document matches both your documents and your subjects, so nothing would be found."}
        </p>

        <div className="rs-group">
          <label className="rs-legend" htmlFor="rs-topic">Research topic (optional)</label>
          <p className="rs-hint" id="rs-topic-hint">
            Questions about anything else are politely refused. Leave empty to ask about anything in your library.
          </p>
          <input
            id="rs-topic"
            className="rs-field"
            type="text"
            maxLength={TOPIC_LIMIT}
            value={form.topic}
            onChange={(e) => change({ topic: e.target.value })}
            placeholder="For example: climate change"
            aria-describedby="rs-topic-hint"
          />
        </div>

        <div className="rs-group">
          <label className="rs-legend" htmlFor="rs-conditions">Extra conditions (optional)</label>
          <p className="rs-hint" id="rs-conditions-hint">
            How you would like answers written. Used only when an AI writer is connected; direct quotes from your
            books ignore this. {form.conditions.length} of {CONDITIONS_LIMIT} characters used.
          </p>
          <textarea
            id="rs-conditions"
            className="rs-field"
            rows={4}
            maxLength={CONDITIONS_LIMIT}
            value={form.conditions}
            onChange={(e) => change({ conditions: e.target.value })}
            placeholder="For example: use simple English and mention sample sizes"
            aria-describedby="rs-conditions-hint"
          />
        </div>

        <RadioGroup
          name="rs-strictness"
          legend="Strictness"
          hint="How closely a passage must match your question."
          choices={STRICTNESS}
          value={form.strictness}
          onChange={(strictness) => change({ strictness })}
        />
        <RadioGroup
          name="rs-length"
          legend="Answer length"
          hint="How much Ustad Kamil should write."
          choices={LENGTHS}
          value={form.answer_length}
          onChange={(answer_length) => change({ answer_length })}
        />

        <div className="rs-actions">
          <button type="submit" className="rs-button" disabled={saving}>
            {saving ? "Saving…" : "Save research settings"}
          </button>
          {dirty && !saving && !status && <span className="rs-hint">You have unsaved changes.</span>}
          <span role="status" className="rs-success">{status?.ok ? status.text : ""}</span>
          <span role="alert" className="rs-error">{status && !status.ok ? status.text : ""}</span>
        </div>
      </form>
    );
  }

  return (
    <section className="rs-panel" aria-labelledby="rs-title">
      <h2 id="rs-title" className="rs-title">Research settings</h2>
      <p>Choose what Ustad Kamil reads and how he answers.</p>
      {body}
    </section>
  );
}
