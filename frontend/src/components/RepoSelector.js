import React, { useState, useEffect } from 'react';

export default function RepoSelector({ availableRepos, selectedRepos, repoSettings, onSave, saving }) {
  const [selected, setSelected] = useState(new Set(selectedRepos));
  const [settings, setSettings] = useState({});

  useEffect(() => {
    setSelected(new Set(selectedRepos));
    const map = {};
    for (const rs of repoSettings) {
      map[rs.repo_name] = rs;
    }
    setSettings(map);
  }, [selectedRepos, repoSettings]);

  const toggleRepo = (fullName) => {
    const next = new Set(selected);
    if (next.has(fullName)) {
      next.delete(fullName);
    } else {
      next.add(fullName);
      if (!settings[fullName]) {
        setSettings({
          ...settings,
          [fullName]: {
            repo_name: fullName,
            enabled: true,
            branch_filters: ['main', 'master'],
            ignore_patterns: [],
          },
        });
      }
    }
    setSelected(next);
  };

  const updateRepoSetting = (fullName, field, value) => {
    setSettings({
      ...settings,
      [fullName]: { ...settings[fullName], [field]: value },
    });
  };

  const handleSave = () => {
    const selectedList = Array.from(selected);
    const settingsList = selectedList.map(
      (name) => settings[name] || { repo_name: name, enabled: true, branch_filters: ['main', 'master'], ignore_patterns: [] }
    );
    onSave(selectedList, settingsList);
  };

  return (
    <div className="card">
      <h2>Repository Selection</h2>
      <p style={{ color: '#8b949e', fontSize: 13, marginBottom: 16 }}>
        Select which repositories the AI reviewer should monitor.
      </p>

      <ul className="repo-list">
        {availableRepos.map((repo) => (
          <li key={repo.full_name}>
            <div className="repo-item">
              <div>
                <span className="name">{repo.full_name}</span>
                {repo.language && <span className="lang"> &middot; {repo.language}</span>}
                {repo.private && <span className="lang"> &middot; Private</span>}
              </div>
              <div className="toggle">
                <input
                  type="checkbox"
                  checked={selected.has(repo.full_name)}
                  onChange={() => toggleRepo(repo.full_name)}
                />
                <span className="slider" onClick={() => toggleRepo(repo.full_name)} />
              </div>
            </div>

            {selected.has(repo.full_name) && settings[repo.full_name] && (
              <div style={{ padding: '8px 12px 12px', borderLeft: '2px solid #30363d', marginLeft: 12, marginBottom: 8 }}>
                <div className="form-group">
                  <label>Branch Filters (comma-separated)</label>
                  <input
                    type="text"
                    value={(settings[repo.full_name].branch_filters || []).join(', ')}
                    onChange={(e) =>
                      updateRepoSetting(
                        repo.full_name,
                        'branch_filters',
                        e.target.value.split(',').map((s) => s.trim()).filter(Boolean)
                      )
                    }
                    placeholder="main, master, develop"
                  />
                </div>
                <div className="form-group">
                  <label>Ignore Patterns (comma-separated)</label>
                  <input
                    type="text"
                    value={(settings[repo.full_name].ignore_patterns || []).join(', ')}
                    onChange={(e) =>
                      updateRepoSetting(
                        repo.full_name,
                        'ignore_patterns',
                        e.target.value.split(',').map((s) => s.trim()).filter(Boolean)
                      )
                    }
                    placeholder="*.test.js, docs/*, *.md"
                  />
                </div>
              </div>
            )}
          </li>
        ))}
      </ul>

      {availableRepos.length === 0 && (
        <p style={{ color: '#8b949e', textAlign: 'center', padding: 24 }}>
          No repositories found. Make sure the GitHub App has access to repositories.
        </p>
      )}

      <button onClick={handleSave} disabled={saving} style={{ marginTop: 12 }}>
        {saving ? 'Saving...' : 'Save Repository Settings'}
      </button>
    </div>
  );
}
