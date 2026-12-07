import { useState, useEffect } from 'react';
import { useAuth } from '../auth/AuthContext';
import { getMyRegistration, createRegistration, patchMyRegistration } from '../../api/registrations';

export function RegistrationDetailView() {
  const { user } = useAuth();
  // Default event ID 11111111-1111-4111-8111-111111111111
  const eventId = '11111111-1111-4111-8111-111111111111';

  const [registration, setRegistration] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Form state for creating / editing
  const [step, setStep] = useState(1);
  const [role, setRole] = useState('participant');
  const [groupCode, setGroupCode] = useState('');
  
  const [firstName, setFirstName] = useState(user?.firstName || '');
  const [lastName, setLastName] = useState(user?.lastName || '');
  const [birthDate, setBirthDate] = useState(user?.birthDate ? user.birthDate.split('T')[0] : '1995-01-01');
  const [email, setEmail] = useState(user?.email || '');
  const [phone, setPhone] = useState(user?.phone || '+420123456789');
  
  const [conditions, setConditions] = useState('');
  const [allergies, setAllergies] = useState('');
  const [medications, setMedications] = useState('');
  const [dietNotes, setDietNotes] = useState('');

  const [isEditing, setIsEditing] = useState(false);

  const fetchReg = async () => {
    try {
      setLoading(true);
      const data = await getMyRegistration(eventId);
      setRegistration(data);
      if (data && data.data) {
        setFirstName(data.data.basic?.firstName || '');
        setLastName(data.data.basic?.lastName || '');
        setBirthDate(data.data.basic?.birthDate || '');
        setEmail(data.data.contact?.email || '');
        setPhone(data.data.contact?.phone || '');
        setConditions(data.data.health?.conditions || '');
        setAllergies(data.data.health?.allergies || '');
        setMedications(data.data.health?.medications || '');
        setDietNotes(data.data.diet?.notes || '');
      }
    } catch (e: any) {
      if (e.status !== 404) {
        setError(e.message || 'Chyba při načítání registrace');
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (user) {
      fetchReg();
    }
  }, [user]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    try {
      const payload = {
        role,
        groupCode: groupCode.trim() ? groupCode.trim() : null,
        data: {
          basic: { firstName, lastName, birthDate },
          contact: { email, phone: phone.trim() ? phone.trim() : null },
          health: {
            conditions: conditions.trim() ? conditions.trim() : null,
            allergies: allergies.trim() ? allergies.trim() : null,
            medications: medications.trim() ? medications.trim() : null,
          },
          diet: { notes: dietNotes.trim() ? dietNotes.trim() : null },
        },
      };
      const res = await createRegistration(eventId, payload);
      setRegistration(res);
      setSuccessMsg('Registrace byla úspěšně vytvořena!');
    } catch (err: any) {
      setError(err.message || 'Registrace selhala');
    }
  };

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    try {
      const payload = {
        data: {
          basic: { firstName, lastName, birthDate },
          contact: { email, phone: phone.trim() ? phone.trim() : null },
          health: {
            conditions: conditions.trim() ? conditions.trim() : null,
            allergies: allergies.trim() ? allergies.trim() : null,
            medications: medications.trim() ? medications.trim() : null,
          },
          diet: { notes: dietNotes.trim() ? dietNotes.trim() : null },
        },
      };
      const res = await patchMyRegistration(eventId, payload);
      setRegistration(res);
      setIsEditing(false);
      setSuccessMsg('Údaje registrace byly úspěšně aktualizovány!');
    } catch (err: any) {
      setError(err.message || 'Aktualizace selhala');
    }
  };

  if (loading) {
    return <div className="p-4 text-gray-600">Načítám detail registrace...</div>;
  }

  // If already registered, show details & code & optional edit mode
  if (registration) {
    return (
      <div className="bg-white shadow rounded-lg p-6 border border-gray-200 space-y-6">
        <div className="flex justify-between items-center border-b pb-4">
          <div>
            <h3 className="text-xl font-bold text-emerald-900">Detail Vaší registrace</h3>
            <p className="text-sm text-gray-500">Výchozí akce • Stav: <span className="font-semibold text-emerald-700">{registration.status}</span></p>
          </div>
          <div className="text-right bg-emerald-50 border border-emerald-200 px-4 py-2 rounded-lg">
            <span className="text-xs text-emerald-800 block font-medium">Unikátní kód registrace:</span>
            <span className="text-2xl font-mono font-bold text-emerald-900 tracking-wider">{registration.code}</span>
          </div>
        </div>

        {successMsg && <div className="bg-emerald-50 border-l-4 border-emerald-500 text-emerald-700 p-3 text-sm" role="alert">{successMsg}</div>}
        {error && <div className="bg-red-50 border-l-4 border-red-500 text-red-700 p-3 text-sm" role="alert">{error}</div>}

        {!isEditing ? (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm bg-gray-50 p-4 rounded-lg">
              <div>
                <p className="text-gray-500 font-medium">Základní údaje</p>
                <p><strong>Jméno:</strong> {registration.data?.basic?.firstName} {registration.data?.basic?.lastName}</p>
                <p><strong>Datum narození:</strong> {registration.data?.basic?.birthDate} (Věk: {registration.ageAtEventStart} let)</p>
                <p><strong>Nezletilý:</strong> {registration.isMinor ? 'Ano' : 'Ne'}</p>
              </div>
              <div>
                <p className="text-gray-500 font-medium">Kontaktní údaje</p>
                <p><strong>E-mail:</strong> {registration.data?.contact?.email}</p>
                <p><strong>Telefon:</strong> {registration.data?.contact?.phone || 'Neuvedeno'}</p>
              </div>
              <div>
                <p className="text-gray-500 font-medium">Zdravotní údaje</p>
                <p><strong>Zdravotní omezení:</strong> {registration.data?.health?.conditions || 'Žádná'}</p>
                <p><strong>Alergie:</strong> {registration.data?.health?.allergies || 'Žádné'}</p>
                <p><strong>Léky:</strong> {registration.data?.health?.medications || 'Žádné'}</p>
              </div>
              <div>
                <p className="text-gray-500 font-medium">Stravování</p>
                <p><strong>Dietní poznámky:</strong> {registration.data?.diet?.notes || 'Žádné'}</p>
              </div>
            </div>

            <div className="flex justify-end">
              <button
                onClick={() => setIsEditing(true)}
                className="bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 rounded text-sm font-semibold shadow transition"
              >
                Upravit údaje registrace
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleUpdate} className="space-y-4">
            <h4 className="font-semibold text-emerald-800">Úprava údajů</h4>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Jméno *</label>
                <input
                  type="text"
                  required
                  value={firstName}
                  onChange={(e) => setFirstName(e.target.value)}
                  className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Příjmení *</label>
                <input
                  type="text"
                  required
                  value={lastName}
                  onChange={(e) => setLastName(e.target.value)}
                  className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Datum narození *</label>
                <input
                  type="date"
                  required
                  value={birthDate}
                  onChange={(e) => setBirthDate(e.target.value)}
                  className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">E-mail *</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Telefon</label>
                <input
                  type="tel"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Zdravotní omezení</label>
                <textarea
                  value={conditions}
                  onChange={(e) => setConditions(e.target.value)}
                  rows={2}
                  className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Alergie</label>
                <textarea
                  value={allergies}
                  onChange={(e) => setAllergies(e.target.value)}
                  rows={2}
                  className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>
            </div>

            <div className="flex justify-end space-x-3 pt-4">
              <button
                type="button"
                onClick={() => setIsEditing(false)}
                className="bg-gray-200 hover:bg-gray-300 text-gray-700 px-4 py-2 rounded text-sm font-semibold transition"
              >
                Zrušit
              </button>
              <button
                type="submit"
                className="bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 rounded text-sm font-semibold shadow transition"
              >
                Uložit změny
              </button>
            </div>
          </form>
        )}
      </div>
    );
  }

  // 4-Step Registration Form if not registered yet
  return (
    <div className="bg-white shadow rounded-lg p-6 border border-gray-200 space-y-6">
      <div className="border-b pb-3">
        <h3 className="text-xl font-bold text-emerald-900">Registrace na výchozí akci</h3>
        <p className="text-xs text-gray-500">Vyplňte prosím údaje v následujících krocích (předvyplněno ze skautISu).</p>
      </div>

      {/* Progress bar */}
      <div className="flex items-center justify-between max-w-md mx-auto mb-6">
        {[1, 2, 3, 4].map((s) => (
          <div key={s} className="flex items-center space-x-2">
            <span className={`w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold ${step === s ? 'bg-emerald-600 text-white' : step > s ? 'bg-emerald-100 text-emerald-800' : 'bg-gray-200 text-gray-600'}`}>
              {s}
            </span>
            <span className="text-xs text-gray-600 hidden sm:inline">
              {s === 1 ? 'Základní' : s === 2 ? 'Kontakt' : s === 3 ? 'Zdravotní' : 'Stravování'}
            </span>
          </div>
        ))}
      </div>

      {error && <div className="bg-red-50 border-l-4 border-red-500 text-red-700 p-3 text-sm" role="alert">{error}</div>}

      <form onSubmit={step === 4 ? handleCreate : (e) => { e.preventDefault(); setStep(step + 1); }} className="space-y-4">
        {step === 1 && (
          <div className="space-y-4 animate-fadeIn">
            <h4 className="font-semibold text-emerald-800 border-b pb-2">1. Základní údaje a role</h4>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Role na akcích *</label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value)}
                className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
              >
                <option value="participant">Účastník</option>
                <option value="group_leader">Vůdce skupiny</option>
              </select>
            </div>
            {role === 'participant' && (
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Kód skupiny (nepovinné pro nezletilé)</label>
                <input
                  type="text"
                  value={groupCode}
                  onChange={(e) => setGroupCode(e.target.value)}
                  placeholder="např. GRP12345"
                  className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>
            )}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Jméno *</label>
                <input
                  type="text"
                  required
                  value={firstName}
                  onChange={(e) => setFirstName(e.target.value)}
                  className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Příjmení *</label>
                <input
                  type="text"
                  required
                  value={lastName}
                  onChange={(e) => setLastName(e.target.value)}
                  className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Datum narození *</label>
              <input
                type="date"
                required
                value={birthDate}
                onChange={(e) => setBirthDate(e.target.value)}
                className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
              />
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-4 animate-fadeIn">
            <h4 className="font-semibold text-emerald-800 border-b pb-2">2. Kontaktní údaje</h4>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">E-mail *</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Telefon</label>
              <input
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+420123456789"
                className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
              />
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="space-y-4 animate-fadeIn">
            <h4 className="font-semibold text-emerald-800 border-b pb-2">3. Zdravotní údaje</h4>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Zdravotní omezení</label>
              <textarea
                value={conditions}
                onChange={(e) => setConditions(e.target.value)}
                rows={2}
                placeholder="Např. astma, úraz kolena..."
                className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Alergie</label>
              <textarea
                value={allergies}
                onChange={(e) => setAllergies(e.target.value)}
                rows={2}
                placeholder="Např. ořechy, penicilin, včelí bodnutí..."
                className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Užívané lékárenské přípravky / léky</label>
              <textarea
                value={medications}
                onChange={(e) => setMedications(e.target.value)}
                rows={2}
                placeholder="Např. Zyrtec 1x denně..."
                className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
              />
            </div>
          </div>
        )}

        {step === 4 && (
          <div className="space-y-4 animate-fadeIn">
            <h4 className="font-semibold text-emerald-800 border-b pb-2">4. Stravovací preference</h4>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Dietní poznámky / stravování</label>
              <textarea
                value={dietNotes}
                onChange={(e) => setDietNotes(e.target.value)}
                rows={3}
                placeholder="Např. vegetarián, bezlepková dieta, bez laktózy..."
                className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:ring-emerald-500 focus:border-emerald-500"
              />
            </div>
          </div>
        )}

        <div className="flex justify-between pt-4">
          {step > 1 ? (
            <button
              type="button"
              onClick={() => setStep(step - 1)}
              className="bg-gray-200 hover:bg-gray-300 text-gray-700 px-4 py-2 rounded text-sm font-semibold transition"
            >
              Zpět
            </button>
          ) : <div />}
          
          <button
            type="submit"
            className="bg-emerald-600 hover:bg-emerald-700 text-white px-6 py-2 rounded text-sm font-semibold shadow transition"
          >
            {step === 4 ? 'Odeslat registraci' : 'Další'}
          </button>
        </div>
      </form>
    </div>
  );
}
