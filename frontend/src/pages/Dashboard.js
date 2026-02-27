import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';

const GITHUB_APP_SLUG = process.env.REACT_APP_GITHUB_APP_SLUG || 'your-app-slug';

export default function Dashboard() {
  const [installationId, setInstallationId] = useState('');
  const navigate = useNavigate();

  const handleLookup = (e) => {
    e.preventDefault();
    if (installationId.trim()) {
      navigate(`/installation/${installationId.trim()}`);
    }
  };

  return (
    <div>
      <div className="card">
        <h2>AI PR Reviewer Dashboard</h2>
        <p style={{ color: '#8b949e', marginBottom: 20 }}>
          Install the GitHub App on your organization or account, then enter your installation ID to configure the AI reviewer.
        </p>
        <a
          href={`https://github.com/apps/${GITHUB_APP_SLUG}/installations/new`}
          target="_blank"
          rel="noopener noreferrer"
        >
          <button>Install GitHub App</button>
        </a>
      </div>

      <div className="card">
        <h2>Manage Installation</h2>
        <form onSubmit={handleLookup}>
          <div className="form-group">
            <label>Installation ID</label>
            <input
              type="text"
              value={installationId}
              onChange={(e) => setInstallationId(e.target.value)}
              placeholder="Enter your GitHub App installation ID"
            />
          </div>
          <button type="submit" disabled={!installationId.trim()}>
            Go to Installation
          </button>
        </form>
      </div>
    </div>
  );
}
