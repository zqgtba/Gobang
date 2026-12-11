"use strict";

// SQLite is authoritative. The per-tab copy is a recovery view while the API is unavailable.
const tabStorage = {
  key: "gobang-studio-active-v3",
  read() {
    try {
      const value = JSON.parse(sessionStorage.getItem(this.key));
      return value?.id && Array.isArray(value.moves) ? value : null;
    } catch {
      return null;
    }
  },
  write(game) {
    try {
      sessionStorage.setItem(this.key, JSON.stringify(game));
      return true;
    } catch {
      return false;
    }
  },
  previous() {
    try {
      const value = JSON.parse(localStorage.getItem("gobang-studio-v1"));
      return Array.isArray(value?.moves) ? value : null;
    } catch {
      return null;
    }
  },
  markMigrated() {
    try {
      localStorage.removeItem("gobang-studio-v1");
    } catch {
      // The migration endpoint deduplicates equivalent old records.
    }
  },
};

const preferences = {
  read(name, fallback) {
    try {
      return JSON.parse(localStorage.getItem("gobang-studio-preference-" + name)) ?? fallback;
    } catch {
      return fallback;
    }
  },
  write(name, value) {
    try {
      localStorage.setItem("gobang-studio-preference-" + name, JSON.stringify(value));
    } catch {
      // Preferences may still be used in memory when storage is unavailable.
    }
  },
};

class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function api(payload) {
  const options = {signal: AbortSignal.timeout(payload?.bailian ? 12000 : 8000)};
  if (payload) {
    options.method = "POST";
    options.headers = {"Content-Type": "application/json"};
    options.body = JSON.stringify(payload);
  }
  const response = await fetch("/api/library", options);
  const result = await response.json();
  if (!response.ok) throw new ApiError(result.error, response.status);
  return result;
}
