import axios from 'axios';

const api = axios.create({
  baseURL: process.env.REACT_APP_API_URL || '/api',
  timeout: 30000,
});

// Attach JWT token to every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Handle 401 globally — redirect to login
api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401) {
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      window.location.href = '/login';
    }
    return Promise.reject(err);
  }
);

// ── Auth ──────────────────────────────────────────────────────────────────────
export const login    = (data) => api.post('/auth/login', data);
export const register = (data) => api.post('/auth/register', data);
export const getMe    = ()     => api.get('/auth/me');

// ── Documents ─────────────────────────────────────────────────────────────────
export const getDocuments    = ()         => api.get('/documents');
export const uploadDocument  = (formData) => api.post('/documents/upload', formData, {
  headers: { 'Content-Type': 'multipart/form-data' },
  timeout: 120000,  // 2 min for large uploads
});
export const deleteDocument  = (id)       => api.delete(`/documents/${id}`);

// ── Chat ──────────────────────────────────────────────────────────────────────
export const getConversations     = ()         => api.get('/chat/conversations');
export const createConversation   = (data)     => api.post('/chat/conversations', data);
export const getMessages          = (convId)   => api.get(`/chat/conversations/${convId}/messages`);
export const sendQuery            = (data)     => api.post('/chat/query', data);
export const deleteConversation   = (id)       => api.delete(`/chat/conversations/${id}`);

export default api;
