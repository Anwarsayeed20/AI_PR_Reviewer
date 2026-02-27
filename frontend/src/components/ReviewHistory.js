import React from 'react';

export default function ReviewHistory({ reviews }) {
  if (!reviews || reviews.length === 0) {
    return (
      <div className="card">
        <h2>Review History</h2>
        <p style={{ color: '#8b949e', textAlign: 'center', padding: 24 }}>
          No reviews yet. Reviews will appear here once PRs are processed.
        </p>
      </div>
    );
  }

  return (
    <div className="card">
      <h2>Review History</h2>
      {reviews.map((review, i) => (
        <div key={i} className="review-item">
          <div className="meta">
            <span className="repo">{review.repo_full_name} #{review.pull_number}</span>
            <span className={`status-badge ${review.status}`}>{review.status}</span>
          </div>
          {review.result && (
            <div style={{ display: 'flex', gap: 16, fontSize: 13 }}>
              <span className="score">Score: {review.result.score}/100</span>
              <span>Issues: {review.result.issues_found}</span>
            </div>
          )}
          {review.error && (
            <div style={{ color: '#f85149', fontSize: 13, marginTop: 4 }}>
              Error: {review.error}
            </div>
          )}
          <div style={{ color: '#8b949e', fontSize: 12, marginTop: 4 }}>
            {review.created_at ? new Date(review.created_at).toLocaleString() : ''}
            {review.head_sha && <span> &middot; {review.head_sha.substring(0, 7)}</span>}
          </div>
        </div>
      ))}
    </div>
  );
}
