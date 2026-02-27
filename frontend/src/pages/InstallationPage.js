import React, { useState, useEffect, useCallback } from 'react';
import { useParams } from 'react-router-dom';
import {
  getInstallation,
  getInstallationInfo,
  getInstallationRepos,
  createInstallationSettings,
  updateInstallationSettings,
  getReviews,
} from '../services/api';
import RepoSelector from '../components/RepoSelector';
import ReviewerConfig from '../components/ReviewerConfig';
import ReviewHistory from '../components/ReviewHistory';

export default function InstallationPage() {
  const { installationId } = useParams();
  const [installation, setInstallation] = useState(null);
  const [info, setInfo] = useState(null);
  const [repos, setRepos] = useState([]);
  const [reviews, setReviews] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [instData, infoData, repoData, reviewData] = await Promise.allSettled([
        getInstallation(installationId),
        getInstallationInfo(installationId),
        getInstallationRepos(installationId),
        getReviews(installationId),
      ]);

      if (instData.status === 'fulfilled') setInstallation(instData.value);
      if (infoData.status === 'fulfilled') setInfo(infoData.value);
      if (repoData.status === 'fulfilled') setRepos(repoData.value.repos || []);
      if (reviewData.status === 'fulfilled') setReviews(reviewData.value.reviews || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [installationId]);

  useEffect(() => { load(); }, [load]);

  const handleSave = async (settings) => {
    setSaving(true);
    setError(null);
    try {
      if (installation) {
        const updated = await updateInstallationSettings(installationId, settings);
        setInstallation(updated);
      } else {
        const created = await createInstallationSettings(installationId, {
          account_login: info?.account?.login || '',
          ...settings,
        });
        setInstallation(created);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <div className="loading">Loading installation...</div>;

  return (
    <div>
      {error && <div className="error">{error}</div>}

      {/* Installation Info */}
      <div className="card">
        <div className="header-row">
          {info?.account?.avatar_url && (
            <img src={info.account.avatar_url} alt="" className="avatar" />
          )}
          <div>
            <h2>{info?.account?.login || `Installation ${installationId}`}</h2>
            <span style={{ color: '#8b949e', fontSize: 13 }}>
              {info?.account?.type || 'Unknown'} &middot; ID: {installationId}
            </span>
          </div>
        </div>
        {info && (
          <div className="info-grid">
            <div className="info-item">
              <label>App</label>
              <div className="value">{info.app_slug}</div>
            </div>
            <div className="info-item">
              <label>Target</label>
              <div className="value">{info.target_type}</div>
            </div>
            <div className="info-item">
              <label>Installed</label>
              <div className="value">{info.created_at ? new Date(info.created_at).toLocaleDateString() : 'N/A'}</div>
            </div>
            <div className="info-item">
              <label>Repos Available</label>
              <div className="value">{repos.length}</div>
            </div>
          </div>
        )}
      </div>

      {/* Reviewer Config */}
      <ReviewerConfig
        config={installation?.reviewer}
        onSave={(reviewer) => handleSave({
          ...installation,
          reviewer,
          selected_repos: installation?.selected_repos || [],
          repo_settings: installation?.repo_settings || [],
        })}
        saving={saving}
      />

      {/* Repo Selection */}
      <RepoSelector
        availableRepos={repos}
        selectedRepos={installation?.selected_repos || []}
        repoSettings={installation?.repo_settings || []}
        onSave={(selected_repos, repo_settings) => handleSave({
          selected_repos,
          repo_settings,
          reviewer: installation?.reviewer,
        })}
        saving={saving}
      />

      {/* Review History */}
      <ReviewHistory reviews={reviews} />
    </div>
  );
}
