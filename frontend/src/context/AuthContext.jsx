import { createContext, useContext } from "react";

export const AuthContext = createContext(null);

export const useAuth = () => useContext(AuthContext);

export const useOperatorAccess = () => {
  const { user } = useAuth();
  return ["operator", "admin"].includes(user?.app_metadata?.role);
};
