import React, { useState, useEffect } from 'react';

const PROVIDER_MODELS = {
  openrouter: [
    'meta-llama/llama-3.1-8b-instruct',
    'meta-llama/llama-3.1-70b-instruct',
    'anthropic/claude-3.5-sonnet',
    'google/gemini-pro-1.5',
    'mistralai/mistral-large-latest',
  ],
  groq: [
    'llama-3.1-8b-instant',
    'llama-3.1-70b-versatile',
    'mixtral-8x7b-32768',
    'gemma2-9b-it',
  ],
  huggingface: [
    'meta-llama/Llama-3.1-8B-Instruct',
    'mistralai/Mistral-7B-Instruct-v0.3',
    'microsoft/Phi-3-mini-4k-instruct',
  ],
  cerebras: [
    'llama3.1-8b',
    'llama3.1-70b',
  ],
};

const defaults = {
  provider: 'openrouter',
  model: 'meta-llama/llama-3.1-8b-instruct',
  temperature: 0.2,
  max_tokens: 4096,
  enabled: true,
};

export default function ReviewerConfig({ config, onSave, saving }) {
  const [form, setForm] = useState(config || defaults);

  useEffect(() => {
    if (config) setForm(config);
  }, [config]);

  const handleProviderChange = (provider) => {
    const models = PROVIDER_MODELS[provider] || [];
    setForm({ ...form, provider, model: models[0] || '' });
  };

  return (
    <div className="card">
      <h2>AI Reviewer Configuration</h2>

      <div className="form-group">
        <label>Reviewer Enabled</label>
        <div className="toggle">
          <input
            type="checkbox"
            checked={form.enabled}
            onChange={(e) => setForm({ ...form, enabled: e.target.checked })}
          />
          <span className="slider" onClick={() => setForm({ ...form, enabled: !form.enabled })} />
        </div>
      </div>

      <div className="form-group">
        <label>AI Provider</label>
        <select
          value={form.provider}
          onChange={(e) => handleProviderChange(e.target.value)}
        >
          <option value="openrouter">OpenRouter</option>
          <option value="groq">Groq</option>
          <option value="huggingface">HuggingFace</option>
          <option value="cerebras">Cerebras</option>
        </select>
      </div>

      <div className="form-group">
        <label>Model</label>
        <select
          value={form.model}
          onChange={(e) => setForm({ ...form, model: e.target.value })}
        >
          {(PROVIDER_MODELS[form.provider] || []).map((m) => (
            <option key={m} value={m}>{m}</option>
          ))}
        </select>
      </div>

      <div className="form-group">
        <label>Temperature: {form.temperature}</label>
        <input
          type="range"
          min="0"
          max="2"
          step="0.1"
          value={form.temperature}
          onChange={(e) => setForm({ ...form, temperature: parseFloat(e.target.value) })}
        />
      </div>

      <div className="form-group">
        <label>Max Tokens</label>
        <input
          type="number"
          min="256"
          max="16384"
          value={form.max_tokens}
          onChange={(e) => setForm({ ...form, max_tokens: parseInt(e.target.value, 10) || 4096 })}
        />
      </div>

      <button onClick={() => onSave(form)} disabled={saving}>
        {saving ? 'Saving...' : 'Save Configuration'}
      </button>
    </div>
  );
}
