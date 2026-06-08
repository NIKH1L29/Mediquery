import React, { useState, useEffect, useCallback } from 'react';
import { useDropzone } from 'react-dropzone';
import { getDocuments, uploadDocument, deleteDocument } from '../api';
import { useAuth } from '../hooks/useAuth';

const CATEGORIES = [
  { value: 'clinical_guideline', label: 'Clinical Guideline' },
  { value: 'discharge_summary',  label: 'Discharge Summary' },
  { value: 'drug_interaction',   label: 'Drug Interaction' },
  { value: 'insurance_policy',   label: 'Insurance Policy' },
  { value: 'general',            label: 'General' },
];

const STATUS_COLOR = {
  ready:      '#16a34a',
  processing: '#d97706',
  failed:     '#dc2626',
};

export default function DocumentsPage() {
  const { user }                        = useAuth();
  const [documents, setDocuments]       = useState([]);
  const [uploading, setUploading]       = useState(false);
  const [category, setCategory]         = useState('general');
  const [uploadMsg, setUploadMsg]       = useState('');
  const [error, setError]               = useState('');

  useEffect(() => { fetchDocs(); }, []);

  const fetchDocs = async () => {
    try {
      const res = await getDocuments();
      setDocuments(res.data.documents);
    } catch {}
  };

  const onDrop = useCallback(async (acceptedFiles) => {
    if (!acceptedFiles.length) return;
    setUploading(true);
    setUploadMsg('');
    setError('');
    try {
      for (const file of acceptedFiles) {
        const fd = new FormData();
        fd.append('file', file);
        fd.append('category', category);
        await uploadDocument(fd);
      }
      setUploadMsg(`✓ ${acceptedFiles.length} file(s) uploaded. Ingestion running in background.`);
      setTimeout(fetchDocs, 2000);
    } catch (err) {
      setError(err.response?.data?.error || 'Upload failed');
    } finally {
      setUploading(false);
    }
  }, [category]);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { 'application/pdf': ['.pdf'] },
    disabled: uploading || user?.role !== 'admin',
  });

  const handleDelete = async (id, name) => {
    if (!window.confirm(`Delete "${name}"? This will remove all its chunks.`)) return;
    try {
      await deleteDocument(id);
      setDocuments(prev => prev.filter(d => d.id !== id));
    } catch {
      setError('Delete failed');
    }
  };

  const formatSize = (bytes) => {
    if (!bytes) return '—';
    return bytes > 1024 * 1024
      ? `${(bytes / 1024 / 1024).toFixed(1)} MB`
      : `${(bytes / 1024).toFixed(0)} KB`;
  };

  return (
    <div style={s.page}>
      <div style={s.header}>
        <a href="/" style={s.back}>← Back to Chat</a>
        <h1 style={s.title}>📄 Document Library</h1>
        <p style={s.subtitle}>{documents.length} documents · {documents.reduce((a,d) => a + (d.chunk_count||0), 0).toLocaleString()} total chunks</p>
      </div>

      {/* Upload area — admin only */}
      {user?.role === 'admin' && (
        <div style={s.uploadSection}>
          <div style={s.catRow}>
            <label style={s.catLabel}>Category:</label>
            <select value={category} onChange={e => setCategory(e.target.value)} style={s.select}>
              {CATEGORIES.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}
            </select>
          </div>

          <div {...getRootProps()} style={{ ...s.dropzone, ...(isDragActive ? s.dropzoneActive : {}) }}>
            <input {...getInputProps()} />
            <div style={s.dropIcon}>📁</div>
            {uploading
              ? <p style={s.dropText}>Uploading...</p>
              : isDragActive
                ? <p style={s.dropText}>Drop PDFs here...</p>
                : <p style={s.dropText}>Drag & drop PDFs here, or <span style={s.link}>click to browse</span></p>
            }
            <p style={s.dropHint}>Only PDF files · Max 20MB each</p>
          </div>

          {uploadMsg && <div style={s.success}>{uploadMsg}</div>}
          {error     && <div style={s.error}>{error}</div>}
        </div>
      )}

      {/* Document table */}
      <div style={s.tableWrap}>
        <table style={s.table}>
          <thead>
            <tr>
              {['Document', 'Category', 'Chunks', 'Size', 'Status', 'Uploaded', user?.role === 'admin' ? 'Action' : ''].map(h => (
                h ? <th key={h} style={s.th}>{h}</th> : null
              ))}
            </tr>
          </thead>
          <tbody>
            {documents.length === 0 && (
              <tr><td colSpan={7} style={s.empty}>No documents uploaded yet.</td></tr>
            )}
            {documents.map(doc => (
              <tr key={doc.id} style={s.tr}>
                <td style={s.td}>
                  <span style={s.docName}>📄 {doc.original_name}</span>
                  <span style={s.docBy}>by {doc.uploaded_by_name || 'System'}</span>
                </td>
                <td style={s.td}>
                  <span style={s.badge}>{CATEGORIES.find(c=>c.value===doc.category)?.label || doc.category}</span>
                </td>
                <td style={{ ...s.td, textAlign: 'center' }}>{doc.chunk_count || '—'}</td>
                <td style={s.td}>{formatSize(doc.file_size)}</td>
                <td style={s.td}>
                  <span style={{ ...s.statusDot, color: STATUS_COLOR[doc.status] || '#666' }}>
                    ● {doc.status}
                  </span>
                </td>
                <td style={s.td}>{new Date(doc.created_at).toLocaleDateString()}</td>
                {user?.role === 'admin' && (
                  <td style={s.td}>
                    <button style={s.delBtn} onClick={() => handleDelete(doc.id, doc.original_name)}>
                      Delete
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

const s = {
  page:         { maxWidth: 960, margin: '0 auto', padding: '28px 20px', fontFamily: 'system-ui, sans-serif' },
  header:       { marginBottom: 24 },
  back:         { color: '#1e88e5', textDecoration: 'none', fontSize: 13 },
  title:        { margin: '8px 0 4px', fontSize: 24, color: '#0d2137', fontWeight: 700 },
  subtitle:     { margin: 0, color: '#6b7280', fontSize: 14 },
  uploadSection:{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: 10,
                  padding: '20px', marginBottom: 24 },
  catRow:       { display: 'flex', alignItems: 'center', gap: 10, marginBottom: 14 },
  catLabel:     { fontWeight: 600, fontSize: 13, color: '#374151' },
  select:       { padding: '6px 10px', borderRadius: 6, border: '1px solid #d1d5db', fontSize: 13 },
  dropzone:     { border: '2px dashed #d1d5db', borderRadius: 8, padding: '32px', textAlign: 'center',
                  cursor: 'pointer', transition: 'border 0.2s' },
  dropzoneActive:{ border: '2px dashed #1e88e5', background: '#f0f7ff' },
  dropIcon:     { fontSize: 36, marginBottom: 8 },
  dropText:     { margin: '0 0 6px', color: '#374151', fontSize: 14 },
  dropHint:     { margin: 0, color: '#9ca3af', fontSize: 12 },
  link:         { color: '#1e88e5', fontWeight: 600 },
  success:      { marginTop: 12, padding: '10px 14px', background: '#f0fdf4',
                  border: '1px solid #bbf7d0', borderRadius: 6, color: '#15803d', fontSize: 13 },
  error:        { marginTop: 12, padding: '10px 14px', background: '#fff0f0',
                  border: '1px solid #ffcdd2', borderRadius: 6, color: '#c62828', fontSize: 13 },
  tableWrap:    { background: '#fff', border: '1px solid #e5e7eb', borderRadius: 10, overflow: 'hidden' },
  table:        { width: '100%', borderCollapse: 'collapse' },
  th:           { padding: '12px 16px', background: '#f9fafb', fontSize: 12,
                  fontWeight: 700, color: '#374151', textAlign: 'left',
                  borderBottom: '1px solid #e5e7eb' },
  tr:           { borderBottom: '1px solid #f3f4f6' },
  td:           { padding: '12px 16px', fontSize: 13, color: '#374151', verticalAlign: 'middle' },
  docName:      { display: 'block', fontWeight: 500, color: '#0d2137' },
  docBy:        { display: 'block', fontSize: 11, color: '#9ca3af', marginTop: 2 },
  badge:        { padding: '2px 8px', background: '#eff6ff', color: '#1d4ed8',
                  borderRadius: 10, fontSize: 11, fontWeight: 500 },
  statusDot:    { fontSize: 12, fontWeight: 500 },
  delBtn:       { padding: '4px 10px', background: '#fff0f0', color: '#c62828',
                  border: '1px solid #ffcdd2', borderRadius: 4, cursor: 'pointer', fontSize: 12 },
  empty:        { textAlign: 'center', padding: '40px', color: '#9ca3af' },
};
