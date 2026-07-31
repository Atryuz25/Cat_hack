// App.jsx -- Root application orchestrator.
// Manages authentication check, session cache, role routing, and global views.

import React, { useState, useEffect } from 'react';
import { api } from './api';
import RoleSelect from './pages/RoleSelect';
import DealerDashboard from './pages/DealerDashboard';
import SiteDashboard from './pages/SiteDashboard';
import { Loader2 } from 'lucide-react';

export default function App() {
  const [user, setUser] = useState(null);
  const [checkingAuth, setCheckingAuth] = useState(true);

  // Check if session is already authenticated on mount
  useEffect(() => {
    checkSession();
  }, []);

  const checkSession = async () => {
    try {
      const me = await api.auth.me();
      if (me && me.role) {
        setUser({
          username: me.role === 'DEALER' ? 'dealer' : 'sm_konkan',
          role: me.role,
          customerId: me.customer_id,
          siteIds: me.site_ids || []
        });
      }
    } catch (err) {
      // Not authenticated, stay on login screen
      setUser(null);
    } finally {
      setCheckingAuth(false);
    }
  };

  const handleLoginSuccess = (userData) => {
    setUser(userData);
  };

  const handleLogout = async () => {
    try {
      await api.auth.logout();
    } catch (err) {
      console.error(err);
    }
    setUser(null);
  };

  if (checkingAuth) {
    return (
      <div className="h-full flex items-center justify-center bg-cat-black">
        <div className="text-center space-y-3">
          <Loader2 className="w-8 h-8 animate-spin text-cat-yellow mx-auto" />
          <p className="text-xs text-neutral-500 uppercase tracking-widest font-semibold">Synchronizing Auth Session...</p>
        </div>
      </div>
    );
  }

  // Auth routing
  if (!user) {
    return <RoleSelect onLoginSuccess={handleLoginSuccess} />;
  }

  // Scoped Role routing
  if (user.role === 'DEALER') {
    return <DealerDashboard user={user} onLogout={handleLogout} />;
  } else {
    return <SiteDashboard user={user} onLogout={handleLogout} />;
  }
}
