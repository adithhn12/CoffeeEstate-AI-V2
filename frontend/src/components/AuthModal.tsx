import React, { useState, useEffect } from 'react';
import { X, Lock, Mail, User, AlertCircle, ArrowRight, Loader2, Sparkles, MapPin, Trees } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

interface AuthModalProps {
  isOpen: boolean;
  onClose: () => void;
  defaultMode?: 'login' | 'register';
}

export const AuthModal: React.FC<AuthModalProps> = ({
  isOpen,
  onClose,
  defaultMode = 'login'
}) => {
  const { login, register } = useAuth();
  const [isLoginMode, setIsLoginMode] = useState(defaultMode === 'login');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  // Estate Onboarding Fields
  const [estateName, setEstateName] = useState('');
  const [estateLocation, setEstateLocation] = useState('Madikeri, Kodagu, Karnataka');
  const [totalAcres, setTotalAcres] = useState('12');
  const [numSections, setNumSections] = useState('4');
  const [totalWorkers, setTotalWorkers] = useState('20');
  const [coffeeVariety, setCoffeeVariety] = useState('Arabica (Selection 795)');

  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setIsLoginMode(defaultMode === 'login');
  }, [defaultMode, isOpen]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      if (isLoginMode) {
        await login(username || email, password);
      } else {
        if (!email.trim() || !username.trim() || !password.trim() || !estateName.trim()) {
          throw new Error('Please fill in all required account and estate fields.');
        }
        await register({
          username,
          email,
          password,
          estate_name: estateName,
          estate_location: estateLocation,
          total_acres: Math.max(0.5, parseFloat(totalAcres) || 12),
          num_sections: Math.min(26, Math.max(1, parseInt(numSections, 10) || 4)),
          total_workers: Math.max(0, parseInt(totalWorkers, 10) || 0),
          coffee_variety: coffeeVariety,
        });
      }
      onClose();
      setUsername('');
      setEmail('');
      setPassword('');
      setEstateName('');
    } catch (err: any) {
      setError(err.message || 'Authentication failed. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm overflow-y-auto"
      onClick={onClose}
    >
      <div
        className={`relative w-full ${isLoginMode ? 'max-w-md' : 'max-w-xl'} bg-white border border-stone-200 rounded-2xl shadow-2xl p-6 sm:p-8 text-stone-900 my-8`}
        onClick={(e) => e.stopPropagation()}
      >
        <button
          onClick={onClose}
          className="absolute top-4 right-4 p-2 text-stone-400 hover:text-stone-700 rounded-lg hover:bg-stone-100 transition cursor-pointer"
          aria-label="Close"
        >
          <X className="w-5 h-5" />
        </button>

        <div className="flex items-center gap-3 mb-5">
          <div className="p-2.5 rounded-xl bg-emerald-50 text-emerald-800 border border-emerald-200">
            <Sparkles className="w-6 h-6" />
          </div>
          <div>
            <h2 className="text-xl font-bold tracking-tight text-stone-950">
              {isLoginMode ? 'Sign In to Coffee Estate AI' : 'Register Account & Estate'}
            </h2>
            <p className="text-xs text-stone-500">
              {isLoginMode
                ? 'Access your estate sections, analyses, and workforce plans'
                : 'Auto-creates your estate and numbered sections (Section A, B, ...)'}
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-4 p-3 bg-rose-50 border border-rose-200 text-rose-800 rounded-xl text-xs flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 text-rose-600" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className={`grid grid-cols-1 ${!isLoginMode ? 'sm:grid-cols-2' : ''} gap-3`}>
            <div>
              <label className="block text-[11px] font-bold uppercase tracking-wider text-stone-700 mb-1">
                {isLoginMode ? 'Username or Email' : 'Username *'}
              </label>
              <div className="relative">
                <User className="w-4 h-4 absolute left-3 top-3 text-stone-400" />
                <input
                  type="text"
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder={isLoginMode ? 'Enter username or email' : 'e.g. nagesh_estate'}
                  className="w-full pl-9 pr-3 py-2 bg-stone-50 border border-stone-300 rounded-xl text-sm focus:outline-none focus:border-emerald-700"
                />
              </div>
            </div>

            {!isLoginMode && (
              <div>
                <label className="block text-[11px] font-bold uppercase tracking-wider text-stone-700 mb-1">
                  Email Address *
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 absolute left-3 top-3 text-stone-400" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="manager@estate.com"
                    className="w-full pl-9 pr-3 py-2 bg-stone-50 border border-stone-300 rounded-xl text-sm focus:outline-none focus:border-emerald-700"
                  />
                </div>
              </div>
            )}
          </div>

          <div>
            <label className="block text-[11px] font-bold uppercase tracking-wider text-stone-700 mb-1">
              Password *
            </label>
            <div className="relative">
              <Lock className="w-4 h-4 absolute left-3 top-3 text-stone-400" />
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Min 6 characters"
                className="w-full pl-9 pr-3 py-2 bg-stone-50 border border-stone-300 rounded-xl text-sm focus:outline-none focus:border-emerald-700"
              />
            </div>
          </div>

          {!isLoginMode && (
            <div className="pt-3 border-t border-stone-200 space-y-3">
              <div className="flex items-center gap-2 text-xs font-bold text-emerald-800 uppercase tracking-wider">
                <Trees className="w-4 h-4" /> Estate Details
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-stone-700 mb-1">
                    Estate Name *
                  </label>
                  <input
                    type="text"
                    required
                    value={estateName}
                    onChange={(e) => setEstateName(e.target.value)}
                    placeholder="e.g. Green Valley Coffee Estate"
                    className="w-full px-3 py-2 bg-stone-50 border border-stone-300 rounded-xl text-sm focus:outline-none focus:border-emerald-700"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-stone-700 mb-1">
                    Location
                  </label>
                  <div className="relative">
                    <MapPin className="w-3.5 h-3.5 absolute left-3 top-3 text-stone-400" />
                    <input
                      type="text"
                      value={estateLocation}
                      onChange={(e) => setEstateLocation(e.target.value)}
                      className="w-full pl-8 pr-3 py-2 bg-stone-50 border border-stone-300 rounded-xl text-sm focus:outline-none focus:border-emerald-700"
                    />
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-stone-700 mb-1">
                    Total Acres
                  </label>
                  <input
                    type="number"
                    step="0.5"
                    min="0.5"
                    required
                    value={totalAcres}
                    onChange={(e) => setTotalAcres(e.target.value)}
                    className="w-full px-3 py-2 bg-stone-50 border border-stone-300 rounded-xl text-sm focus:outline-none focus:border-emerald-700"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-stone-700 mb-1">
                    Sections
                  </label>
                  <input
                    type="number"
                    min="1"
                    max="26"
                    required
                    value={numSections}
                    onChange={(e) => setNumSections(e.target.value)}
                    className="w-full px-3 py-2 bg-stone-50 border border-stone-300 rounded-xl text-sm focus:outline-none focus:border-emerald-700"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-stone-700 mb-1">
                    Workers
                  </label>
                  <input
                    type="number"
                    min="0"
                    value={totalWorkers}
                    onChange={(e) => setTotalWorkers(e.target.value)}
                    className="w-full px-3 py-2 bg-stone-50 border border-stone-300 rounded-xl text-sm focus:outline-none focus:border-emerald-700"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-stone-700 mb-1">
                    Variety
                  </label>
                  <select
                    value={coffeeVariety}
                    onChange={(e) => setCoffeeVariety(e.target.value)}
                    className="w-full px-2 py-2 bg-stone-50 border border-stone-300 rounded-xl text-xs focus:outline-none focus:border-emerald-700"
                  >
                    <option value="Arabica (Selection 795)">Arabica (S795)</option>
                    <option value="Arabica (Chandragiri)">Arabica (Chandragiri)</option>
                    <option value="Robusta (CxR)">Robusta (CxR)</option>
                    <option value="Yellow Bourbon">Yellow Bourbon</option>
                    <option value="Mixed Arabica & Robusta">Mixed</option>
                  </select>
                </div>
              </div>
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full mt-2 py-2.5 px-4 bg-estate-800 hover:bg-estate-900 text-white font-semibold rounded-xl text-sm flex items-center justify-center gap-2 transition disabled:opacity-60 cursor-pointer"
          >
            {loading ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <>
                {isLoginMode ? 'Sign In' : 'Create Account & Estate'}
                <ArrowRight className="w-4 h-4" />
              </>
            )}
          </button>
        </form>

        <div className="mt-5 pt-4 border-t border-stone-100 text-center text-xs text-stone-600">
          {isLoginMode ? "Don't have an estate account?" : 'Already registered?'}{' '}
          <button
            type="button"
            onClick={() => {
              setIsLoginMode(!isLoginMode);
              setError(null);
            }}
            className="font-bold text-emerald-800 hover:underline cursor-pointer"
          >
            {isLoginMode ? 'Register Estate' : 'Sign In'}
          </button>
        </div>
      </div>
    </div>
  );
};
