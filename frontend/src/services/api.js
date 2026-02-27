const API_BASE = process.env.REACT_APP_API_URL || 'http://localhost:8000';

async function request(path, options = {}) {
  const resp = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options,
  });
  if (!resp.ok) {
    const text = await resp.text();
    throw new Error(`API Error ${resp.status}: ${text}`);
  }
  return resp.json();
}

export async function getInstallation(installationId) {
  return request(`/installations/${installationId}`);
}

export async function createInstallationSettings(installationId, settings) {
  return request(`/installations/${installationId}/settings`, {
    method: 'POST',
    body: JSON.stringify(settings),
  });
}

export async function updateInstallationSettings(installationId, settings) {
  return request(`/installations/${installationId}/settings`, {
    method: 'PUT',
    body: JSON.stringify(settings),
  });
}

export async function getInstallationRepos(installationId) {
  return request(`/installations/${installationId}/repos`);
}

export async function getInstallationInfo(installationId) {
  return request(`/installations/${installationId}/info`);
}

export async function getReviews(installationId, repo = null) {
  const params = repo ? `?repo=${encodeURIComponent(repo)}` : '';
  return request(`/installations/${installationId}/reviews${params}`);
}
