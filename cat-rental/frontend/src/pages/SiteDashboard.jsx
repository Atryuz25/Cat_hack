// SiteDashboard.jsx -- Customer Site Manager View.
// Styled to mimic an industrial rugged scanning tablet screen.
// Enforces multi-tenant scopes, check-in intents, and validation warning notes.

import React, { useState, useEffect } from 'react';
import { api } from '../api';
import { StatCard, TrustBar, EmptyState } from '../components/Common';
import { 
  LogOut, MapPin, Play, PlusCircle, Check, Loader2, ArrowRightLeft,
  AlertTriangle, Hammer, ShieldAlert
} from 'lucide-react';

export default function SiteDashboard({ user, onLogout }) {
  const [equipmentList, setEquipmentList] = useState([]);
  const [requests, setRequests] = useState([]);
  const [alertsList, setAlertsList] = useState([]);
  const [benchmarkData, setBenchmarkData] = useState(null);
  const [activeSite, setActiveSite] = useState(user.siteIds[0] || '');
  const [loading, setLoading] = useState(false);

  // Form states
  const [activeTab, setActiveTab] = useState('assets'); 
  const [selectedEqId, setSelectedEqId] = useState('');
  const [operators, setOperators] = useState([]);

  // Check-In fields
  const [checkinOperator, setCheckinOperator] = useState('');
  const [checkinJob, setCheckinJob] = useState('EXCAVATION');
  const [checkinHrs, setCheckinHrs] = useState(8);
  const [checkinDays, setCheckinDays] = useState(14);
  const [checkinNotes, setCheckinNotes] = useState('');
  const [checkinPhoto, setCheckinPhoto] = useState(null);
  const [checkinSuccess, setCheckinSuccess] = useState('');

  // Check-Out fields
  const [checkoutNotes, setCheckoutNotes] = useState('');
  const [checkoutPhoto, setCheckoutPhoto] = useState(null);
  const [activeRentalDetails, setActiveRentalDetails] = useState(null);
  const [selectedAssetDetail, setSelectedAssetDetail] = useState(null);

  // Request fields
  const [reqType, setReqType] = useState('Excavator');
  const [reqSpec, setReqSpec] = useState(20);
  const [reqHrs, setReqHrs] = useState(8);
  const [reqDuration, setReqDuration] = useState(14);
  const [validationNote, setValidationNote] = useState('');
  const [showWarning, setShowWarning] = useState(false);

  const siteNames = {
    "S001": "Nashik Yard",
    "S002": "Pune Site 2",
    "S003": "Bhiwandi Yard",
    "S004": "Panvel Site 4",
    "S005": "Hinjewadi Site 5",
    "S006": "Nashik Site 6"
  };

  useEffect(() => {
    fetchData();
    fetchOperators();
  }, [activeSite]);

  const fetchData = async () => {
    setLoading(true);
    try {
      const eq = await api.equipment.list();
      setEquipmentList(eq.filter(e => e.site_id === activeSite));

      const reqs = await api.requests.list();
      setRequests(reqs.filter(r => r.site_id === activeSite));

      const al = await api.detection.getAlerts();
      setAlertsList(al);

      const bench = await api.decision.getBenchmarks();
      setBenchmarkData(bench);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const fetchOperators = async () => {
    try {
      setOperators([
        { id: 'OP101', name: 'Ramesh Kumar' },
        { id: 'OP106', name: 'Vikram Singh' },
        { id: 'OP203', name: 'Sanjay Sharma' },
        { id: 'OP301', name: 'Amit Patel' },
      ]);
      setCheckinOperator('OP101');
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    if (activeSite && reqType && reqSpec) {
      const delayDebounce = setTimeout(async () => {
        try {
          const res = await api.requests.validate({
            site_id: activeSite,
            equipment_type: reqType,
            spec_tonnes: Number(reqSpec)
          });
          if (res.note) {
            setValidationNote(res.note);
            setShowWarning(true);
          } else {
            setValidationNote('');
            setShowWarning(false);
          }
        } catch (err) {
          console.error(err);
        }
      }, 500);
      return () => clearTimeout(delayDebounce);
    }
  }, [reqType, reqSpec, activeSite]);

  const handleRaiseRequest = async (e) => {
    e.preventDefault();
    try {
      const today = new Date();
      const end = new Date();
      end.setDate(today.getDate() + Number(reqDuration));

      await api.requests.create({
        site_id: activeSite,
        equipment_type: reqType,
        min_spec_tonnes: Number(reqSpec),
        start_date: today.toISOString(),
        end_date: end.toISOString(),
        expected_hours_day: Number(reqHrs)
      });

      setReqSpec(20);
      setValidationNote('');
      setShowWarning(false);
      setActiveTab('requests');
      fetchData();
    } catch (err) {
      alert(err.message);
    }
  };

  const handleFileChange = (e, setPhotoState) => {
    const file = e.target.files[0];
    if (file) {
      const reader = new FileReader();
      reader.onloadend = () => {
        setPhotoState(reader.result);
      };
      reader.readAsDataURL(file);
    }
  };

  const handleCheckin = async (e) => {
    e.preventDefault();
    if (!selectedEqId) return;

    try {
      await api.equipment.checkin(selectedEqId, {
        operator_id: checkinOperator,
        site_id: activeSite,
        job_type: checkinJob,
        expected_hours_day: Number(checkinHrs),
        expected_days: Number(checkinDays),
        condition_notes: checkinNotes || 'Arrived in good condition.',
        photo_b64: checkinPhoto
      });

      setCheckinSuccess(`Success! checked in. Trust Score Updated.`);
      setSelectedEqId('');
      setCheckinNotes('');
      setCheckinPhoto(null);
      setTimeout(() => {
        setCheckinSuccess('');
        setActiveTab('assets');
        fetchData();
      }, 2500);
    } catch (err) {
      alert(err.message);
    }
  };

  const loadRentalForCheckout = async (eqId) => {
    setSelectedEqId(eqId);
    try {
      const detail = await api.equipment.get(eqId);
      const checkinLog = detail.condition_logs.find(c => c.phase === 'CHECKIN');
      setActiveRentalDetails(checkinLog ? checkinLog.notes : 'No check-in notes found');
    } catch (err) {
      console.error(err);
    }
  };

  const handleFetchAssetDetails = async (eqId) => {
    try {
      const detail = await api.equipment.get(eqId);
      setSelectedAssetDetail(detail);
    } catch (err) {
      console.error(err);
    }
  };

  const handleCheckout = async (e) => {
    e.preventDefault();
    try {
      await api.equipment.checkout(selectedEqId, {
        condition_notes: checkoutNotes || 'Returned successfully',
        photo_b64: checkoutPhoto
      });
      setSelectedEqId('');
      setCheckoutNotes('');
      setCheckoutPhoto(null);
      setActiveRentalDetails(null);
      fetchData();
    } catch (err) {
      alert(err.message);
    }
  };

  return (
    <div className="h-full flex flex-col bg-[#0C0C0C]">
      {/* Top Scoped Header */}
      <header className="bg-[#111111] border-b-2 border-[#222222] px-6 py-4 flex items-center justify-between">
        <div className="flex items-center space-x-3">
          <div className="bg-cat-yellow text-[#0C0C0C] font-black px-3 py-1.5 rounded-none text-xs">CAT</div>
          <div>
            <h1 className="text-xs font-black text-slate-100 uppercase tracking-widest">
              {siteNames[activeSite] || activeSite} Portal
            </h1>
            <p className="text-[9px] text-[#888888] font-bold uppercase tracking-widest mt-0.5">Site Terminal</p>
          </div>
        </div>
        
        <div className="flex items-center space-x-4">
          <div className="flex items-center space-x-2">
            <MapPin className="w-4 h-4 text-cat-yellow" />
            <select
              value={activeSite}
              onChange={(e) => setActiveSite(e.target.value)}
              className="bg-[#0C0C0C] border border-[#2D2D2D] px-2.5 py-1 text-xs text-slate-200 focus:outline-none"
            >
              {user.siteIds.map(s => (
                <option key={s} value={s}>{siteNames[s] || s}</option>
              ))}
            </select>
          </div>

          <button
            onClick={onLogout}
            className="p-1.5 bg-[#1C1C1C] border border-[#2D2D2D] text-neutral-400 hover:text-white transition"
            title="Log Out"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* Main Container */}
      <main className="flex-1 overflow-y-auto p-6 max-w-7xl w-full mx-auto space-y-6">
        
        {/* Navigation Tabs */}
        <div className="flex space-x-1.5 border-b-2 border-[#222222]">
          <button
            onClick={() => setActiveTab('assets')}
            className={`pb-3 px-4 text-[10px] font-extrabold uppercase tracking-widest transition-all duration-100 ${activeTab === 'assets' ? 'text-cat-yellow border-b-2 border-cat-yellow' : 'text-neutral-500 hover:text-slate-300'}`}
          >
            On-Site Fleet
          </button>
          <button
            onClick={() => setActiveTab('requests')}
            className={`pb-3 px-4 text-[10px] font-extrabold uppercase tracking-widest transition-all duration-100 ${activeTab === 'requests' ? 'text-cat-yellow border-b-2 border-cat-yellow' : 'text-neutral-500 hover:text-slate-300'}`}
          >
            Site Requests
          </button>
          <button
            onClick={() => setActiveTab('alerts')}
            className={`pb-3 px-4 text-[10px] font-extrabold uppercase tracking-widest transition-all duration-100 relative ${activeTab === 'alerts' ? 'text-cat-yellow border-b-2 border-cat-yellow' : 'text-neutral-500 hover:text-slate-300'}`}
          >
            Alerts
            {alertsList.length > 0 && (
              <span className="ml-1.5 bg-red-600 text-black px-1.5 py-0.2 rounded-none text-[9px] font-extrabold">
                {alertsList.length}
              </span>
            )}
          </button>
          <button
            onClick={() => setActiveTab('benchmarks')}
            className={`pb-3 px-4 text-[10px] font-extrabold uppercase tracking-widest transition-all duration-100 ${activeTab === 'benchmarks' ? 'text-cat-yellow border-b-2 border-cat-yellow' : 'text-neutral-500 hover:text-slate-300'}`}
          >
            Regional Benchmarks
          </button>
        </div>

        {/* Tab Content */}
        {loading ? (
          <div className="flex items-center justify-center py-24">
            <Loader2 className="w-8 h-8 animate-spin text-cat-yellow" />
          </div>
        ) : (
          <>
            {/* ASSETS TAB */}
            {activeTab === 'assets' && (
              <div className="space-y-6">
                
                {/* Mobile scan mock workflows */}
                <div className="grid grid-cols-2 gap-4">
                  <button 
                    onClick={() => setActiveTab('checkin')}
                    className="p-5 cat-panel bg-[#141414] hover:bg-[#1A1A1A] border-cat-yellow flex flex-col items-center justify-center text-center group"
                  >
                    <PlusCircle className="w-8 h-8 text-cat-yellow mb-2 transition-transform group-hover:scale-105" />
                    <span className="font-extrabold text-xs uppercase tracking-wider block">Scan & Check In Machine</span>
                    <span className="text-[9px] text-[#888888] uppercase font-bold tracking-widest mt-1.5">Start runtime logging & assign operators</span>
                  </button>
                  
                  <button 
                    onClick={() => {
                      setActiveTab('assets');
                      const inUse = equipmentList.find(e => e.status === 'IN_USE');
                      if (inUse) loadRentalForCheckout(inUse.id);
                    }}
                    className="p-5 cat-panel bg-[#141414] hover:bg-[#1A1A1A] flex flex-col items-center justify-center text-center group"
                  >
                    <ArrowRightLeft className="w-8 h-8 text-neutral-400 mb-2 transition-transform group-hover:scale-105" />
                    <span className="font-extrabold text-xs uppercase tracking-wider block">Check Out & Release</span>
                    <span className="text-[9px] text-[#888888] uppercase font-bold tracking-widest mt-1.5">Stop runtime logging & audit release wear</span>
                  </button>
                </div>

                {/* Scoped Fleet List */}
                <div className="space-y-4">
                  <h3 className="text-[10px] font-extrabold text-[#888888] uppercase tracking-widest">Active Site Fleet</h3>
                  
                  {equipmentList.length === 0 ? (
                    <EmptyState 
                      title="No Equipment Checked-in"
                      message="No assets are currently registered to this site. Scan tags to check in a dispatched machine."
                    />
                  ) : (
                    <div className="grid md:grid-cols-2 gap-4">
                      {equipmentList.map(eq => (
                        <div key={eq.id} className="p-5 cat-panel bg-[#141414] flex justify-between items-start">
                          <div>
                            <div className="flex items-center space-x-2">
                              <span className="font-extrabold text-slate-100 font-mono text-sm">{eq.id}</span>
                              <span className="text-[9px] text-[#888888] font-bold uppercase tracking-wider">{eq.type} ({eq.spec_tonnes}t)</span>
                            </div>

                            <div className="mt-4 grid grid-cols-2 gap-x-6 gap-y-2 text-xs">
                              <div>
                                <span className="text-neutral-500 block text-[9px] uppercase font-bold tracking-wider">Status</span>
                                <span className={`font-semibold ${eq.status === 'IN_USE' ? 'text-cat-yellow' : 'text-neutral-400'}`}>{eq.status}</span>
                              </div>
                              <div>
                                <span className="text-neutral-500 block text-[9px] uppercase font-bold tracking-wider">Operator</span>
                                <span className="font-semibold">{eq.operator_id || 'Unassigned'}</span>
                              </div>
                              {eq.check_in_at && (
                                <div className="col-span-2 border-t border-[#222222]/40 pt-1">
                                  <span className="text-neutral-500 block text-[9px] uppercase">Checked In At</span>
                                  <span className="font-semibold font-mono text-[10px] text-slate-350">{new Date(eq.check_in_at).toLocaleString('en-IN', { hour12: false })}</span>
                                </div>
                              )}
                              {eq.expected_return_at && (
                                <div className="col-span-2 border-t border-[#222222]/40 pt-1">
                                  <span className="text-neutral-500 block text-[9px] uppercase">Expected Return At</span>
                                  <span className="font-semibold font-mono text-[10px] text-slate-350">{new Date(eq.expected_return_at).toLocaleString('en-IN', { hour12: false })}</span>
                                </div>
                              )}
                            </div>
                          </div>

                          <div className="flex flex-col items-end justify-between h-full space-y-4">
                            <TrustBar score={eq.trust_score} />
                            <div className="flex flex-col items-end space-y-2">
                              <button
                                onClick={() => handleFetchAssetDetails(eq.id)}
                                className="text-xs font-bold text-cat-yellow uppercase tracking-wider hover:underline"
                              >
                                Inspect Details
                              </button>
                              {eq.status === 'IN_USE' && (
                                <button
                                  onClick={() => loadRentalForCheckout(eq.id)}
                                  className="text-xs font-bold text-[#ff4d4d] hover:text-red-400 uppercase tracking-wider hover:underline"
                                >
                                  Check Out
                                </button>
                              )}
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Check-Out Dialog */}
                {selectedEqId && activeRentalDetails !== null && (
                  <div className="fixed inset-0 bg-cat-black/80 backdrop-blur-sm flex items-center justify-center p-4 z-50">
                    <form onSubmit={handleCheckout} className="max-w-md w-full p-6 cat-panel bg-[#141414] border-[#2C2C2C]">
                      <h3 className="text-xs font-black uppercase tracking-widest text-cat-yellow mb-1">Check Out {selectedEqId}</h3>
                      <p className="text-[9px] text-[#888888] font-bold uppercase tracking-widest">Concludes the rental logging window.</p>

                      <div className="my-4 p-3 bg-[#0C0C0C] border border-[#222222] rounded-none text-xs">
                        <span className="text-[9px] font-bold text-neutral-500 uppercase tracking-widest block mb-1">Check-In Wear State Details</span>
                        <p className="italic text-slate-300">"{activeRentalDetails}"</p>
                      </div>

                      <div className="space-y-3">
                        <label className="block text-[10px] font-bold text-neutral-400 uppercase tracking-widest">
                          Check-Out Condition Notes
                        </label>
                        <textarea
                          value={checkoutNotes}
                          onChange={(e) => setCheckoutNotes(e.target.value)}
                          className="w-full cat-input h-20 text-xs"
                          placeholder="Detail release condition, damage, or wear..."
                        />
                      </div>

                      <div>
                        <label className="block text-[9px] font-extrabold text-[#888888] uppercase tracking-widest mb-1.5">
                          Photo Evidence (Condition capture)
                        </label>
                        <input
                          type="file"
                          accept="image/*"
                          capture="environment"
                          onChange={(e) => handleFileChange(e, setCheckoutPhoto)}
                          className="w-full cat-input text-xs"
                        />
                        {checkoutPhoto && <img src={checkoutPhoto} alt="Checkout" className="mt-2 h-20 object-cover border border-[#2D2D2D]"/>}
                      </div>

                      <div className="pt-2 flex space-x-3 justify-end font-bold uppercase tracking-wider">
                        <button 
                          type="button" 
                          onClick={() => { setSelectedEqId(''); setActiveRentalDetails(null); }}
                          className="px-4 py-2 text-neutral-400 hover:text-white"
                        >
                          Cancel
                        </button>
                        <button type="submit" className="btn-cat-primary py-2 px-4">
                          Confirm Release
                        </button>
                      </div>
                    </form>
                  </div>
                )}
              </div>
            )}

            {/* CHECK-IN MOBILIZED MOCK TERMINAL */}
            {activeTab === 'checkin' && (
              <div className="max-w-lg mx-auto cat-panel p-6 bg-[#141414] border-cat-yellow relative overflow-hidden">
                {/* Visual scan bar overlay */}
                <div className="absolute top-0 left-0 right-0 h-1 bg-cat-yellow/30 animate-pulse"></div>
                
                <h3 className="text-xs font-black uppercase tracking-widest text-cat-yellow flex items-center mb-1">
                  <Play className="w-4 h-4 mr-2" /> SCANNER check-in portal
                </h3>
                <p className="text-[9px] text-[#888888] font-bold uppercase tracking-widest">Starts logs. Reciprocity triggers trust update.</p>

                {checkinSuccess ? (
                  <div className="my-8 py-6 px-4 bg-emerald-950/20 border border-emerald-800/40 text-emerald-400 text-center rounded-none flex flex-col items-center justify-center">
                    <Check className="w-8 h-8 mb-2" />
                    <p className="font-extrabold uppercase tracking-wider text-xs">{checkinSuccess}</p>
                  </div>
                ) : (
                  <form onSubmit={handleCheckin} className="mt-6 space-y-4 text-xs">
                    
                    <div>
                      <label className="block text-[9px] font-extrabold text-[#888888] uppercase tracking-widest mb-1.5">
                        SCAN CODE / SELECT MACHINE ID
                      </label>
                      <input
                        type="text"
                        required
                        value={selectedEqId}
                        onChange={(e) => setSelectedEqId(e.target.value)}
                        className="w-full cat-input"
                        placeholder="e.g. EQX1004"
                      />
                    </div>

                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="block text-[9px] font-extrabold text-[#888888] uppercase tracking-widest mb-1.5">
                          Assigned Operator
                        </label>
                        <select
                          value={checkinOperator}
                          onChange={(e) => setCheckinOperator(e.target.value)}
                          className="w-full cat-input"
                        >
                          {operators.map(op => (
                            <option key={op.id} value={op.id}>{op.name} ({op.id})</option>
                          ))}
                        </select>
                      </div>

                      <div>
                        <label className="block text-[9px] font-extrabold text-[#888888] uppercase tracking-widest mb-1.5">
                          Job Type Intent
                        </label>
                        <select
                          value={checkinJob}
                          onChange={(e) => setCheckinJob(e.target.value)}
                          className="w-full cat-input"
                        >
                          <option value="EXCAVATION">EXCAVATION</option>
                          <option value="LOADING">LOADING</option>
                          <option value="GRADING">GRADING</option>
                          <option value="HAULING">HAULING</option>
                          <option value="STANDBY">STANDBY</option>
                        </select>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="block text-[9px] font-extrabold text-[#888888] uppercase tracking-widest mb-1.5">
                          Expected Daily Utilisation (Hrs)
                        </label>
                        <input
                          type="number"
                          required
                          min="1"
                          max="24"
                          value={checkinHrs}
                          onChange={(e) => setCheckinHrs(e.target.value)}
                          className="w-full cat-input"
                        />
                      </div>

                      <div>
                        <label className="block text-[9px] font-extrabold text-[#888888] uppercase tracking-widest mb-1.5">
                          Estimated Duration (Days)
                        </label>
                        <input
                          type="number"
                          required
                          min="1"
                          value={checkinDays}
                          onChange={(e) => setCheckinDays(e.target.value)}
                          className="w-full cat-input"
                        />
                      </div>
                    </div>

                    <div>
                      <label className="block text-[9px] font-extrabold text-[#888888] uppercase tracking-widest mb-1.5">
                        Condition Notes (Wear state/Tire tread)
                      </label>
                      <textarea
                        value={checkinNotes}
                        onChange={(e) => setCheckinNotes(e.target.value)}
                        className="w-full cat-input h-16"
                        placeholder="State any visual issues or diagnostics alerts..."
                      />
                    </div>

                    <div>
                      <label className="block text-[9px] font-extrabold text-[#888888] uppercase tracking-widest mb-1.5">
                        Receipt Condition Photo
                      </label>
                      <input
                        type="file"
                        accept="image/*"
                        capture="environment"
                        onChange={(e) => handleFileChange(e, setCheckinPhoto)}
                        className="w-full cat-input text-xs"
                      />
                      {checkinPhoto && <img src={checkinPhoto} alt="Checkin" className="mt-2 h-20 object-cover border border-[#2D2D2D]"/>}
                    </div>

                    <div className="pt-4 flex space-x-3 justify-end font-bold uppercase tracking-wider">
                      <button 
                        type="button" 
                        onClick={() => setActiveTab('assets')}
                        className="px-4 py-2 text-neutral-400"
                      >
                        Cancel
                      </button>
                      <button type="submit" className="btn-cat-primary py-2 px-6">
                        Confirm Check-In
                      </button>
                    </div>

                  </form>
                )}
              </div>
            )}

            {/* REQUESTS TAB */}
            {activeTab === 'requests' && (
              <div className="grid lg:grid-cols-3 gap-6 items-start">
                
                {/* Raise Request Form */}
                <div className="lg:col-span-1 cat-panel p-5 bg-[#141414] border-neutral-850">
                  <h4 className="text-[10px] font-extrabold text-slate-100 uppercase tracking-widest flex items-center mb-4">
                    <PlusCircle className="w-4 h-4 mr-1.5 text-cat-yellow" /> Raise Request
                  </h4>
                  
                  <form onSubmit={handleRaiseRequest} className="space-y-4 text-xs">
                    <div>
                      <label className="block text-[9px] font-extrabold text-[#888888] uppercase tracking-widest mb-1.5">
                        Machine Type
                      </label>
                      <select
                        value={reqType}
                        onChange={(e) => setReqType(e.target.value)}
                        className="w-full cat-input"
                      >
                        <option value="Excavator">Excavator</option>
                        <option value="Bulldozer">Bulldozer</option>
                        <option value="Crane">Crane</option>
                        <option value="Grader">Grader</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-[9px] font-extrabold text-[#888888] uppercase tracking-widest mb-1.5">
                        Minimum Spec Required (Tonnes)
                      </label>
                      <input
                        type="number"
                        required
                        value={reqSpec}
                        onChange={(e) => setReqSpec(e.target.value)}
                        className="w-full cat-input"
                      />
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="block text-[9px] font-extrabold text-[#888888] uppercase tracking-widest mb-1.5">
                          Daily Util (Hrs)
                        </label>
                        <input
                          type="number"
                          required
                          value={reqHrs}
                          onChange={(e) => setReqHrs(e.target.value)}
                          className="w-full cat-input"
                        />
                      </div>
                      <div>
                        <label className="block text-[9px] font-extrabold text-[#888888] uppercase tracking-widest mb-1.5">
                          Duration (Days)
                        </label>
                        <input
                          type="number"
                          required
                          value={reqDuration}
                          onChange={(e) => setReqDuration(e.target.value)}
                          className="w-full cat-input"
                        />
                      </div>
                    </div>

                    {/* Pre-positioning Validation Hook warning dialog */}
                    {showWarning && validationNote && (
                      <div className="p-3 bg-amber-950/20 border border-amber-800/40 text-amber-500 rounded-none flex items-start space-x-2">
                        <AlertTriangle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                        <div>
                          <span className="font-extrabold block text-[9px] uppercase tracking-wider">Site Deviation Warning</span>
                          <span className="text-[10px] leading-tight block mt-1 font-semibold">{validationNote}</span>
                        </div>
                      </div>
                    )}

                    <button type="submit" className="w-full btn-cat-primary py-2.5 mt-2">
                      Submit Request
                    </button>
                  </form>
                </div>

                {/* Requests List */}
                <div className="lg:col-span-2 space-y-4">
                  <h4 className="text-[10px] font-extrabold text-[#888888] uppercase tracking-widest">Request History</h4>
                  
                  {requests.length === 0 ? (
                    <EmptyState 
                      title="No Request Records"
                      message="No request actions have been recorded yet."
                    />
                  ) : (
                    <div className="cat-panel bg-[#141414] overflow-hidden">
                      <div className="grid grid-cols-12 cat-table-header">
                        <div className="col-span-3">Spec Type</div>
                        <div className="col-span-5">Request Parameters</div>
                        <div className="col-span-2 text-center">Validation</div>
                        <div className="col-span-2 text-right">Status</div>
                      </div>

                      <div className="divide-y divide-[#222222]">
                        {requests.map(req => (
                          <div key={req.id} className="grid grid-cols-12 items-center py-3.5 px-4 text-xs cat-table-row">
                            <div className="col-span-3 font-bold text-slate-200">
                              {req.equipment_type} <span className="text-[9px] text-[#888888] font-mono block">({req.min_spec_tonnes}t min)</span>
                            </div>
                            
                            <div className="col-span-5 text-neutral-400 text-[10px]">
                              Expected: {new Date(req.start_date).toLocaleDateString()} to {new Date(req.end_date).toLocaleDateString()}
                              <span className="block mt-0.5 font-mono text-slate-350">{req.expected_hours_day} hrs/day expected utilization</span>
                            </div>

                            <div className="col-span-2 text-center flex justify-center">
                              {req.validation_note ? (
                                <span className="p-1 bg-amber-950/20 border border-amber-900/40 text-amber-500 cursor-help" title={req.validation_note}>
                                  <AlertTriangle className="w-3.5 h-3.5" />
                                </span>
                              ) : (
                                <span className="text-[#555555]">-</span>
                              )}
                            </div>

                            <div className="col-span-2 text-right">
                              <span className={`px-2 py-0.5 rounded-none text-[9px] font-extrabold uppercase tracking-wider ${
                                req.status === 'REQUESTED' ? 'bg-[#222222] text-[#888888]' :
                                req.status === 'FULFILLED' ? 'bg-emerald-950/20 border border-emerald-800/40 text-emerald-400' :
                                'bg-blue-950/20 border border-blue-800/40 text-blue-400'
                              }`}>
                                {req.status}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>

              </div>
            )}

            {/* ALERTS TAB */}
            {activeTab === 'alerts' && (
              <div className="space-y-4">
                <h3 className="text-[10px] font-extrabold text-[#888888] uppercase tracking-widest">Active Site Alerts</h3>
                
                {alertsList.length === 0 ? (
                  <EmptyState 
                    title="All Clear"
                    message="No active warnings or return reminders for this site."
                    icon={Check}
                  />
                ) : (
                  <div className="space-y-3">
                    {alertsList.map((alert, idx) => (
                      <div key={idx} className="p-4 cat-panel bg-[#141414] border-red-900/30 flex items-start space-x-3 text-xs">
                        <div className={`p-2 ${alert.tier === 'OVERDUE' || alert.tier === 'TRANSIT_BREACH' ? 'bg-red-950/30 text-red-500 border border-red-900/30' : 'bg-amber-950/30 text-amber-500 border border-amber-900/30'}`}>
                          <AlertTriangle className="w-4 h-4" />
                        </div>
                        <div>
                          <div className="flex items-center space-x-2">
                            <span className="font-extrabold font-mono text-slate-100">{alert.equipment_id}</span>
                            <span className={`px-2 py-0.2 text-[9px] font-extrabold uppercase tracking-widest ${alert.tier === 'OVERDUE' ? 'bg-red-950 text-red-400 border border-red-900/40' : 'bg-amber-950 text-amber-400 border border-amber-900/40'}`}>
                              {alert.tier}
                            </span>
                          </div>
                          <p className="text-neutral-400 mt-1 font-semibold">{alert.message}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* REGIONAL BENCHMARKS TAB */}
            {activeTab === 'benchmarks' && benchmarkData && (
              <div className="space-y-6">
                <div className="cat-panel p-6 bg-[#141414] border-neutral-850 space-y-4">
                  <h3 className="text-xs font-extrabold text-slate-100 uppercase tracking-widest flex items-center">
                    <Hammer className="w-4 h-4 mr-2 text-cat-yellow" /> Anonymised Fleet Performance Benchmarking
                  </h3>
                  <p className="text-[11px] text-neutral-400">
                    By sharing your operational telemetry, you unlock peer benchmarks across all regional job sites.
                  </p>
                  
                  <div className="grid md:grid-cols-3 gap-6 pt-2">
                    <div className="p-4 bg-[#0C0C0C] border border-[#222222]">
                      <span className="text-[9px] uppercase tracking-wider text-neutral-500 font-extrabold block">My Site Fleet Utilisation</span>
                      <span className="text-2xl font-bold mt-1 block text-cat-yellow font-mono">{Math.round((benchmarkData.my_site_utilisation ?? 0.68) * 100)}%</span>
                    </div>
                    <div className="p-4 bg-[#0C0C0C] border border-[#222222]">
                      <span className="text-[9px] uppercase tracking-wider text-neutral-500 font-extrabold block">Regional Peer Average</span>
                      <span className="text-2xl font-bold mt-1 block text-slate-300 font-mono">{Math.round((benchmarkData.regional_avg_utilisation ?? 0.58) * 100)}%</span>
                    </div>
                    <div className="p-4 bg-[#0C0C0C] border border-[#222222]">
                      <span className="text-[9px] uppercase tracking-wider text-neutral-500 font-extrabold block">Efficiency Percentile Rank</span>
                      <span className="text-2xl font-bold mt-1 block text-emerald-400 font-mono">Top {100 - (benchmarkData.percentile_rank ?? 75)}%</span>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </>
        )}
      </main>

      {/* Selected Asset Inspection Drawer Overlay */}
      {selectedAssetDetail && (
        <div className="fixed inset-0 bg-[#0C0C0C]/80 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="max-w-2xl w-full max-h-[85vh] overflow-y-auto p-6 cat-panel bg-[#141414] border-[#2C2C2C] space-y-6 text-xs text-slate-300">
            
            {/* Header */}
            <div className="flex justify-between items-start border-b border-[#222222] pb-4">
              <div>
                <div className="flex items-center space-x-2">
                  <h3 className="text-base font-extrabold text-slate-100 font-mono">{selectedAssetDetail.id}</h3>
                  <span className="px-2 py-0.5 rounded-none bg-neutral-900 border border-[#2D2D2D] text-slate-400 font-extrabold text-[9px] uppercase tracking-wider">{selectedAssetDetail.status}</span>
                </div>
                <p className="text-[10px] text-neutral-400 mt-1 uppercase font-bold tracking-widest">{selectedAssetDetail.type} ({selectedAssetDetail.spec_tonnes}t spec)</p>
              </div>
              <button 
                onClick={() => setSelectedAssetDetail(null)}
                className="text-neutral-500 hover:text-white font-bold"
              >
                ✕
              </button>
            </div>

            {/* Content Section */}
            <div className="grid md:grid-cols-2 gap-6">
              {/* Left: General Stats */}
              <div className="space-y-4">
                <h4 className="font-extrabold text-neutral-400 uppercase tracking-widest text-[9px]">General Parameters</h4>
                
                <div className="grid grid-cols-2 gap-3 p-4 bg-[#0C0C0C] border border-[#222222] rounded-none">
                  <div>
                    <span className="text-neutral-500 block text-[9px] uppercase">Rented Site</span>
                    <span className="font-semibold">{siteNames[selectedAssetDetail.site_id] || selectedAssetDetail.site_id || 'Dealer Yard'}</span>
                  </div>
                  <div>
                    <span className="text-neutral-500 block text-[9px] uppercase">Active Operator</span>
                    <span className="font-semibold">{selectedAssetDetail.operator_id || 'None'}</span>
                  </div>
                  <div>
                    <span className="text-neutral-500 block text-[9px] uppercase">Day Rate</span>
                    <span className="font-semibold font-mono">₹{selectedAssetDetail.day_rate_inr.toLocaleString('en-IN')}/day</span>
                  </div>
                  <div>
                    <span className="text-neutral-500 block text-[9px] uppercase">Data Trust Score</span>
                    <div className="mt-1"><TrustBar score={selectedAssetDetail.trust_score} /></div>
                  </div>
                  {selectedAssetDetail.dispatched_at && (
                    <div className="col-span-2 border-t border-[#222222]/50 pt-1">
                      <span className="text-neutral-500 block text-[9px] uppercase">Dispatched At</span>
                      <span className="font-semibold font-mono text-slate-350">
                        {new Date(selectedAssetDetail.dispatched_at).toLocaleString('en-IN', { hour12: false })}
                      </span>
                    </div>
                  )}
                  {selectedAssetDetail.check_in_at && (
                    <div className="col-span-2 border-t border-[#222222]/50 pt-1">
                      <span className="text-neutral-500 block text-[9px] uppercase">Checked In At</span>
                      <span className="font-semibold font-mono text-slate-350">
                        {new Date(selectedAssetDetail.check_in_at).toLocaleString('en-IN', { hour12: false })}
                      </span>
                    </div>
                  )}
                  {selectedAssetDetail.expected_return_at && (
                    <div className="col-span-2 border-t border-[#222222]/50 pt-1">
                      <span className="text-neutral-500 block text-[9px] uppercase">Expected Return At</span>
                      <span className="font-semibold font-mono text-slate-350">
                        {new Date(selectedAssetDetail.expected_return_at).toLocaleString('en-IN', { hour12: false })}
                      </span>
                    </div>
                  )}
                </div>

                {/* Condition Note Logs */}
                <div className="space-y-2">
                  <h4 className="font-extrabold text-neutral-400 uppercase tracking-widest text-[9px]">Wear State Audit Trail</h4>
                  {selectedAssetDetail.condition_logs && selectedAssetDetail.condition_logs.length === 0 ? (
                    <p className="italic text-neutral-600">No condition notes logged</p>
                  ) : (
                    <div className="space-y-2 max-h-40 overflow-y-auto">
                      {selectedAssetDetail.condition_logs && selectedAssetDetail.condition_logs.map((log, idx) => (
                        <div key={idx} className="p-3 bg-[#0C0C0C] rounded-none border border-[#222222]">
                          <div className="flex justify-between text-[9px] font-bold text-neutral-500 mb-1">
                            <span>{log.phase}</span>
                            <span>{new Date(log.created_at).toLocaleString()}</span>
                          </div>
                          <p className="italic text-slate-300">"{log.notes}"</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

            </div>

            {/* Footer */}
            <div className="border-t border-[#222222] pt-4 flex justify-end">
              <button 
                onClick={() => setSelectedAssetDetail(null)}
                className="btn-cat-primary py-2 px-6"
              >
                Close Inspector
              </button>
            </div>

          </div>
        </div>
      )}
    </div>
  );
}
