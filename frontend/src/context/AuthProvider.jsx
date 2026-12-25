import { readOAuthCallback } from "./oauthCallback";
import React, { useEffect, useState } from "react";
import { beginOAuth, getUser, sessionStorageKey as storageKey, signInWithPassword, signOut as supabaseSignOut, signUp } from "../api/supabase";

import { AuthContext } from "./AuthContext";
const storeSession = (session) => localStorage.setItem(storageKey, JSON.stringify(session));

export function AuthProvider({ children }) {
  const [session, setSession] = useState(null);
  const [user, setUser] = useState(null);
  const [isLoading, setIsLoading] = useState(true);

  const [authError, setAuthError] = useState(null);
  const [ready, setReady] = useState(false);
  const restoring = React.useRef(null);

  useEffect(() => {
    let active = true;
    const restore = async () => {
      const callback = readOAuthCallback(window.location.href);
      if (callback) {
        window.history.replaceState(window.history.state, "", callback.cleanPath);
        localStorage.removeItem(storageKey);
        if (callback.error) return { error: callback.error };
      }
      const saved = callback?.session ?? JSON.parse(localStorage.getItem(storageKey) || "null");
      if (!saved?.access_token) return {};
      const nextUser = await getUser(saved.access_token);
      if (!nextUser?.id) throw new Error("Invalid session");
      storeSession(saved);
      return { saved, nextUser };
    };

    // StrictMode repeats effects. Consume the redirect and validate its token once.
    restoring.current ??= restore();
    restoring.current.then(({ saved, nextUser, error }) => {
      if (!active) return;
      setAuthError(error ?? null);
      setSession(saved ?? null);
      setUser(nextUser ?? null);
    }).catch(() => {
      if (active) setAuthError("Could not verify your session. Please sign in again.");
    }).finally(() => {
      if (active) {
        setIsLoading(false);
        setReady(true);
      }
    });
    return () => { active = false; };
  }, []);

  if (!ready) return <div role="status" className="grid min-h-screen place-items-center">Checking your session…</div>;

  const completeAuth = async (request) => {
    setAuthError(null);
    setIsLoading(true);
    try {
      const nextSession = await request();
      if (!nextSession?.access_token) return { data: nextSession, error: null };
      const nextUser = nextSession.user || await getUser(nextSession.access_token);
      storeSession(nextSession);
      setSession(nextSession);
      setUser(nextUser);
      return { data: { session: nextSession, user: nextUser }, error: null };
    } catch (error) {
      return { data: null, error };
    } finally {
      setIsLoading(false);
    }
  };

  const signInWithEmail = (email, password) => completeAuth(() => signInWithPassword(email, password));
  const signUpWithEmail = (email, password, fullName) => completeAuth(() => signUp(email, password, fullName));
  const signInWithOAuth = async (provider) => {
    try {
      beginOAuth(provider);
      return { data: null, error: null };
    } catch (error) {
      return { data: null, error };
    }
  };
  const signOut = async () => {
    setIsLoading(true);
    try {
      if (session?.access_token) await supabaseSignOut();
      return { error: null };
    } catch (error) {
      return { error };
    } finally {
      localStorage.removeItem(storageKey);
      setUser(null);
      setSession(null);
      setIsLoading(false);
    }
  };

  return <AuthContext.Provider value={{ user, session, authError, isLoading, isAuthenticated: Boolean(user), signInWithEmail, signUpWithEmail, signInWithOAuth, signOut, getSession: () => session }}>{children}</AuthContext.Provider>;
}
