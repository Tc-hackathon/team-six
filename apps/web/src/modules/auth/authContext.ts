import { createContext, useContext } from 'react';

import type { DemoPersonaKey, User } from './api';

export type AuthStatus = 'loading' | 'authenticated' | 'unauthenticated';

export interface AuthContextValue {
  user: User | null;
  status: AuthStatus;
  isDemoMode: boolean;
  isSwitchingPersona: boolean;
  login: (email: string, password: string) => Promise<User>;
  switchDemoPersona: (persona: DemoPersonaKey) => Promise<User>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth doit être utilisé à l’intérieur de <AuthProvider>.');
  }
  return context;
}
