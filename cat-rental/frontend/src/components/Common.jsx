// Common.jsx -- Caterpillar Branded Shared Components.
// Formatted for data density, uppercase headings, and monospace identifiers.

import React from 'react';
import { ShieldCheck, ShieldAlert, Shield, Info } from 'lucide-react';

// Format INR currency beautifully (e.g. ₹4,82,000) using clean monospaced font
export function Money({ value }) {
  const formatter = new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0
  });
  return <span className="font-mono font-bold text-slate-100">{formatter.format(value)}</span>;
}

// Custom Trust score meter (0..1) styled as a segmented industrial grid bar
export function TrustBar({ score }) {
  let color = 'bg-red-600';
  let Icon = ShieldAlert;
  if (score >= 0.8) {
    color = 'bg-emerald-600';
    Icon = ShieldCheck;
  } else if (score >= 0.40) {
    color = 'bg-amber-600';
    Icon = Shield;
  }

  // Draw 5 block segments for trust instead of a continuous round slider
  const segments = [0.2, 0.4, 0.6, 0.8, 1.0];

  return (
    <div className="flex items-center space-x-2">
      <Icon className={`w-3.5 h-3.5 ${score >= 0.8 ? 'text-emerald-400' : score >= 0.4 ? 'text-amber-400' : 'text-red-500'}`} />
      <div className="flex space-x-0.5">
        {segments.map((seg, idx) => (
          <div 
            key={idx} 
            className={`w-3 h-2 ${score >= seg ? color : 'bg-[#222222]'}`}
            title={`Threshold: ${seg * 100}%`}
          />
        ))}
      </div>
      <span className="text-[10px] font-mono font-bold text-slate-400">{Math.round(score * 100)}%</span>
    </div>
  );
}

// Indicator dot for alerts based on severity
export function SeverityDot({ severity }) {
  let color = 'bg-blue-500';
  if (severity === 'CRITICAL') color = 'bg-red-650 animate-pulse';
  else if (severity === 'HIGH') color = 'bg-orange-500';
  else if (severity === 'MEDIUM') color = 'bg-amber-600';
  return (
    <span className="relative flex h-2 w-2">
      {severity === 'CRITICAL' && (
        <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-75"></span>
      )}
      <span className={`relative inline-flex rounded-full h-2 w-2 ${color}`}></span>
    </span>
  );
}

// Stat Card - Heavy dark steel card with bold font
export function StatCard({ label, value, subtext, icon: Icon, isYellow = false }) {
  return (
    <div className={`p-4 cat-panel bg-[#141414] ${isYellow ? 'border-cat-yellow' : 'border-[#222222]'}`}>
      <div className="flex justify-between items-start">
        <div className="space-y-1">
          <p className="text-[9px] font-extrabold text-[#888888] uppercase tracking-widest">{label}</p>
          <h3 className={`text-xl font-black ${isYellow ? 'text-cat-yellow' : 'text-slate-100'}`}>{value}</h3>
          {subtext && <p className="text-[9px] text-neutral-500">{subtext}</p>}
        </div>
        {Icon && (
          <div className={`p-2 ${isYellow ? 'bg-cat-yellow/10 text-cat-yellow border border-cat-yellow/20' : 'bg-[#1C1C1C] border border-[#2D2D2D] text-neutral-400'}`}>
            <Icon className="w-4 h-4" />
          </div>
        )}
      </div>
    </div>
  );
}

// Empty state block
export function EmptyState({ title, message, icon: Icon = Info }) {
  return (
    <div className="flex flex-col items-center justify-center p-10 text-center border-2 border-dashed border-[#222222] bg-[#141414]/30">
      <Icon className="w-8 h-8 text-neutral-600 mb-3" />
      <h4 className="text-slate-200 font-bold uppercase tracking-wider text-xs">{title}</h4>
      <p className="text-neutral-500 text-[10px] mt-1 max-w-sm">{message}</p>
    </div>
  );
}
