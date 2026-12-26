import axios from "axios";

const API_BASE_URL =
  import.meta.env.VITE_API_URL || "http://localhost:8000";

const API = axios.create({
  baseURL: API_BASE_URL,
});

// Attach JWT token to every request
API.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem("token");

    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }

    return config;
  },
  (error) => Promise.reject(error)
);

// Global response handling
API.interceptors.response.use(
  (response) => response,
  (error) => {
    console.error("API ERROR:", {
      url: error.config?.url,
      method: error.config?.method,
      status: error.response?.status,
      data: error.response?.data,
    });

    if (error.response?.status === 401) {
      localStorage.removeItem("token");
      localStorage.removeItem("user");
      window.location.href = "/login";
    }

    return Promise.reject(error);
  }
);

// ─────────────────────────────────────────────
// AUTH
// ─────────────────────────────────────────────

export const registerUser = (data) =>
  API.post("/auth/register", data);

export const loginUser = (email, password) => {
  const form = new URLSearchParams();

  form.append("username", email);
  form.append("password", password);

  return axios.post(
    `${API_BASE_URL}/auth/login`,
    form,
    {
      headers: {
        "Content-Type":
          "application/x-www-form-urlencoded",
      },
    }
  );
};

export const getMe = () =>
  API.get("/auth/me");

// ─────────────────────────────────────────────
// PDF UPLOAD
// ─────────────────────────────────────────────

export const uploadPDF = (
  file,
  category = "",
  description = ""
) => {
  const fd = new FormData();

  fd.append("file", file);

  if (category) {
    fd.append("category", category);
  }

  if (description) {
    fd.append("description", description);
  }

  return API.post("/upload/pdf", fd, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
  });
};

export const uploadPDFWithProgress = (
  file,
  onProgress,
  category = "",
  description = ""
) => {
  const fd = new FormData();

  fd.append("file", file);

  if (category) {
    fd.append("category", category);
  }

  if (description) {
    fd.append("description", description);
  }

  return API.post("/upload/pdf", fd, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
    timeout: 10 * 60 * 1000,
    onUploadProgress: (progressEvent) => {
      const total = progressEvent.total || file.size;
      if (onProgress && total) {
        const percent = Math.round(
          (progressEvent.loaded * 100) /
            total
        );

        onProgress(Math.min(percent, 100));
      }
    },
  });
};

export const getMyDocs = () =>
  API.get("/upload/my-docs");

export const deleteDoc = (id) =>
  API.delete(`/upload/${id}`);

export const getDocPreview = (id) =>
  API.get(`/upload/${id}/preview`);

export const toggleFavorite = (id) =>
  API.post(`/upload/${id}/favorite`);

export const getStats = () =>
  API.get("/upload/stats");

export const getDocs = () =>
  API.get("/upload/docs");

export const deleteDocById = (id) =>
  API.delete(`/upload/docs/${id}`);

export const getAllDocs = () =>
  API.get("/upload/docs/all");

// ─────────────────────────────────────────────
// QUERY
// ─────────────────────────────────────────────

export const askQuestion = (question, docIds = []) =>
  API.post("/query/ask", {
    question,
    ...(docIds.length ? { doc_ids: docIds } : {}),
  });

export const getHistoryItem = (id) =>
  API.get(`/query/history/${encodeURIComponent(id)}`);

// Images need the auth header, so they are fetched as blobs.
export const getImageBlob = (url) =>
  API.get(url, { responseType: "blob" }).then((res) => res.data);

export const getPageImage = (docId, page) =>
  getImageBlob(`/upload/${docId}/pages/${page}`);

// Research context settings
export const getResearchSettings = () => API.get("/settings/research");
export const saveResearchSettings = (data) => API.put("/settings/research", data);
export const getResearchOptions = () => API.get("/settings/research/options");

// Website settings: the first is public, the rest need an administrator
// Sent without the token, so it can never end a session.
export const getSite = () => axios.get(`${API_BASE_URL}/site`);
export const getSiteSettings = () => API.get("/admin/settings");
export const saveSiteSettings = (data) => API.put("/admin/settings", data);
export const getOverview = () => API.get("/admin/overview");
export const getUsers = (search = "") => API.get("/admin/users", { params: { search } });
export const setUserRole = (id, role) => API.put(`/admin/users/${id}/role`, { role });

export const getHistory = () =>
  API.get("/query/history");

export const deleteHistoryItem = (id) => {
  if (id === undefined || id === null) {
    throw new Error("Missing chat history ID");
  }

  return API.delete(`/query/history/${encodeURIComponent(id)}`);
};

export const clearHistory = () =>
  API.delete("/query/history");

// ─────────────────────────────────────────────
// FEEDBACK
// ─────────────────────────────────────────────

export const submitFeedback = (
  query_id,
  rating,
  comment = ""
) =>
  API.post("/feedback/", {
    query_id,
    rating,
    comment,
  });

export default API;
