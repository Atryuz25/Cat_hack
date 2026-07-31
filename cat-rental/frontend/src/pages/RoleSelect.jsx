// RoleSelect.jsx -- Industrial Sign-in and Role Selection Portal.
// Designed with high contrast Caterpillar grid lines and heavy typography.

import React, { useState } from 'react';
import { api } from '../api';
import { Shield, Key, AlertCircle, HardHat } from 'lucide-react';

export default function RoleSelect({ onLoginSuccess }) {
  const [username, setUsername] = useState('dealer'); 
  const [password, setPassword] = useState('dealer123');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const data = await api.auth.login(username, password);
      const me = await api.auth.me();
      
      onLoginSuccess({
        username: data.name,
        role: data.role,
        customerId: me.customer_id,
        siteIds: me.site_ids,
      });
    } catch (err) {
      setError(err.message || 'Invalid username or password');
    } finally {
      setLoading(false);
    }
  };

  const setHelper = (user, pass) => {
    setUsername(user);
    setPassword(pass);
    setError('');
  };

  return (
    <div className="min-h-full flex items-center justify-center py-12 px-4 sm:px-6 lg:px-8 bg-[#0C0C0C]">
      <div className="max-w-md w-full p-8 cat-panel bg-[#141414] border-[#2C2C2C]">
        
        {/* Brand Triangle Header */}
        <div className="text-center">
          <div className="inline-flex p-3 bg-cat-yellow/10 border border-cat-yellow/30 text-cat-yellow mb-3">
            <HardHat className="w-7 h-7" />
          </div>
          
          {/* Caterpillar Brand Header */}
          <div className="space-y-1">
            <h2 className="text-2xl font-black text-white tracking-widest font-sans">
              CATERPILLAR
            </h2>
            <div className="h-[4px] w-24 bg-cat-yellow mx-auto"></div>
          </div>

          <p className="mt-4 text-[10px] uppercase font-bold tracking-widest text-[#888888]">
            Smart Rental Tracking Portal
          </p>
        </div>

        {/* Form Panel */}
        <form className="mt-8 space-y-5" onSubmit={handleSubmit}>
          {error && (
            <div className="p-3 bg-red-950/20 border border-red-800/40 text-red-400 rounded-none flex items-center space-x-2 text-xs">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              <span className="font-semibold">{error}</span>
            </div>
          )}

          <div className="space-y-4">
            <div>
              <label className="block text-[9px] font-extrabold text-[#888888] uppercase tracking-widest mb-1.5">
                USER IDENTIFICATION (ID)
              </label>
              <div className="relative">
                <input
                  type="text"
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full cat-input pl-10"
                  placeholder="e.g. dealer"
                  disabled={loading}
                />
                <Shield className="w-4 h-4 text-neutral-600 absolute left-3 top-3" />
              </div>
            </div>

            <div>
              <label className="block text-[9px] font-extrabold text-[#888888] uppercase tracking-widest mb-1.5">
                PASSCODE SECURE ACCESS
              </label>
              <div className="relative">
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full cat-input pl-10"
                  placeholder="••••••••"
                  disabled={loading}
                />
                <Key className="w-4 h-4 text-neutral-600 absolute left-3 top-3" />
              </div>
            </div>
          </div>

          <div>
            <button
              type="submit"
              disabled={loading}
              className="w-full btn-cat-primary py-3"
            >
              {loading ? 'Authorizing Access...' : 'Secure Sign In'}
            </button>
          </div>
        </form>

        {/* Quick Credentials selection */}
        <div className="pt-6 mt-6 border-t border-[#222222]">
          <p className="text-[9px] font-extrabold text-neutral-500 uppercase tracking-widest mb-3">
            Quick Connect Credentials
          </p>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <button
              onClick={() => setHelper('dealer', 'dealer123')}
              className="p-3 text-left bg-[#1C1C1C] border border-[#2D2D2D] hover:border-cat-yellow transition duration-100 flex flex-col justify-between"
            >
              <span className="font-extrabold block text-slate-200 uppercase tracking-wider text-[10px]">Dealer Portal</span>
              <span className="text-[9px] font-mono text-neutral-500 mt-1">dealer / dealer123</span>
            </button>
            <button
              onClick={() => setHelper('sm_konkan', 'site123')}
              className="p-3 text-left bg-[#1C1C1C] border border-[#2D2D2D] hover:border-cat-yellow transition duration-100 flex flex-col justify-between"
            >
              <span className="font-extrabold block text-slate-200 uppercase tracking-wider text-[10px]">Site Manager</span>
              <span className="text-[9px] font-mono text-neutral-500 mt-1">sm_konkan / site123</span>
            </button>
          </div>
        </div>

      </div>
    </div>
  );
}
