import { useState } from 'react';
import { createRegistration } from '../../api/registrations';
import { useAuth } from '../auth/AuthContext';

interface RegistrationModalProps {
  eventId: string;
  eventName: string;
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

export function RegistrationModal({ eventId, eventName, isOpen, onClose, onSuccess }: RegistrationModalProps) {
  const { user } = useAuth();
  const [step, setStep] = useState<number>(1); // 1: Role & Basic, 2: Contact, 3: Health, 4: Diet, 5: Confirmation
  
  const [role, setRole] = useState<string>('participant');
  const [firstName, setFirstName] = useState(user?.firstName || '');
  const [lastName, setLastName] = useState(user?.lastName || '');
  const [birthDate, setBirthDate] = useState(user?.birthDate || '1995-05-15');
  
  const [email, setEmail] = useState(user?.email || '');
  const [phone, setPhone] = useState(user?.phone || '+420123456789');

  const [conditions, setConditions] = useState('');
  const [allergies, setAllergies] = useState('');
  const [medications, setMedications] = useState('');

  const [dietNotes, setDietNotes] = useState('');

  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successReg, setSuccessReg] = useState<any | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSubmitting(true);

    try {
      const payload = {
        role,
        groupCode: null,
        data: {
          basic: {
            firstName,
            lastName,
            birthDate,
          },
          contact: {
            email,
            phone: phone || null,
          },
          health: {
            conditions: conditions || null,
            allergies: allergies || null,
            medications: medications || null,
          },
          diet: {
            notes: dietNotes || null,
          }
        }
      };

      const res = await createRegistration(eventId, payload);
      setSuccessReg(res);
      setStep(5); // Confirmation step
      onSuccess();
    } catch (err: any) {
      if (err.code === 'ALREADY_REGISTERED') {
        setErrorMsg('Tento uživatel je již na akci registrován.');
      } else if (err.code === 'EVENT_FULL') {
        setErrorMsg('Kapacita akce je již naplněna.');
      } else if (err.code === 'REGISTRATION_CLOSED') {
        setErrorMsg('Registrace na tuto akci je uzavřena.');
      } else if (err.code === 'LEADER_MUST_BE_ADULT') {
        setErrorMsg('Vedení družiny (group_leader) vyžaduje plnoletost.');
      } else {
        setErrorMsg(err.message || 'Chyba při odesílání registrace.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-50 p-4" role="dialog" aria-modal="true">
      <div className="bg-white rounded-lg shadow-xl max-w-xl w-full p-6 relative max-h-[90vh] overflow-y-auto">
        <button
          onClick={onClose}
          className="absolute top-4 right-4 text-gray-400 hover:text-gray-600 font-bold text-lg"
          aria-label="Zavřít"
        >
          ✕
        </button>

        <h3 className="text-xl font-bold text-emerald-900 mb-1">Registrace na akci</h3>
        <p className="text-xs text-gray-500 mb-6">{eventName}</p>

        {step < 5 && (
          <div className="flex mb-6 text-xs font-semibold border-b border-gray-200 pb-3">
            <span className={`flex-1 text-center ${step === 1 ? 'text-emerald-700 border-b-2 border-emerald-600 pb-2' : 'text-gray-400'}`}>1. Základní údaje</span>
            <span className={`flex-1 text-center ${step === 2 ? 'text-emerald-700 border-b-2 border-emerald-600 pb-2' : 'text-gray-400'}`}>2. Kontakt</span>
            <span className={`flex-1 text-center ${step === 3 ? 'text-emerald-700 border-b-2 border-emerald-600 pb-2' : 'text-gray-400'}`}>3. Zdravotní</span>
            <span className={`flex-1 text-center ${step === 4 ? 'text-emerald-700 border-b-2 border-emerald-600 pb-2' : 'text-gray-400'}`}>4. Stravování</span>
          </div>
        )}

        {errorMsg && (
          <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 text-sm rounded">
            {errorMsg}
          </div>
        )}

        {step === 1 && (
          <div className="space-y-4 text-sm">
            <div>
              <label className="block font-medium text-gray-700 mb-1" htmlFor="role-select">Role na akcích (US-F2.1)</label>
              <select
                id="role-select"
                value={role}
                onChange={(e) => setRole(e.target.value)}
                className="w-full border border-gray-300 rounded p-2"
              >
                <option value="participant">Účastník (participant)</option>
                <option value="group_leader">Vůdce družiny (group_leader - vyžaduje plnoletost)</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-gray-700 mb-1" htmlFor="first-name">Jméno *</label>
              <input
                id="first-name"
                type="text"
                required
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                className="w-full border border-gray-300 rounded p-2"
              />
            </div>
            <div>
              <label className="block font-medium text-gray-700 mb-1" htmlFor="last-name">Příjmení *</label>
              <input
                id="last-name"
                type="text"
                required
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                className="w-full border border-gray-300 rounded p-2"
              />
            </div>
            <div>
              <label className="block font-medium text-gray-700 mb-1" htmlFor="birth-date">Datum narození *</label>
              <input
                id="birth-date"
                type="date"
                required
                value={birthDate}
                onChange={(e) => setBirthDate(e.target.value)}
                className="w-full border border-gray-300 rounded p-2"
              />
              <p className="text-xs text-gray-500 mt-1">Předvyplněno ze skautISu.</p>
            </div>
            <div className="flex justify-end pt-4">
              <button
                type="button"
                onClick={() => setStep(2)}
                className="bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 rounded font-semibold text-sm shadow transition"
              >
                Pokračovat →
              </button>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-4 text-sm">
            <div>
              <label className="block font-medium text-gray-700 mb-1" htmlFor="email-input">E-mail *</label>
              <input
                id="email-input"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full border border-gray-300 rounded p-2"
              />
            </div>
            <div>
              <label className="block font-medium text-gray-700 mb-1" htmlFor="phone-input">Telefonní číslo</label>
              <input
                id="phone-input"
                type="text"
                placeholder="+420123456789"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                className="w-full border border-gray-300 rounded p-2"
              />
            </div>
            <div className="flex justify-between pt-4">
              <button
                type="button"
                onClick={() => setStep(1)}
                className="border border-gray-300 px-4 py-2 rounded text-gray-700 hover:bg-gray-50"
              >
                ← Zpět
              </button>
              <button
                type="button"
                onClick={() => setStep(3)}
                className="bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 rounded font-semibold text-sm shadow transition"
              >
                Pokračovat →
              </button>
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="space-y-4 text-sm">
            <div>
              <label className="block font-medium text-gray-700 mb-1" htmlFor="conditions-input">Zdravotní omezení / potíže</label>
              <textarea
                id="conditions-input"
                value={conditions}
                onChange={(e) => setConditions(e.target.value)}
                className="w-full border border-gray-300 rounded p-2"
                placeholder="Např. astma, úraz kolena..."
              />
            </div>
            <div>
              <label className="block font-medium text-gray-700 mb-1" htmlFor="allergies-input">Alergie</label>
              <textarea
                id="allergies-input"
                value={allergies}
                onChange={(e) => setAllergies(e.target.value)}
                className="w-full border border-gray-300 rounded p-2"
                placeholder="Např. penicilin, včelí bodnutí, ořechy..."
              />
            </div>
            <div>
              <label className="block font-medium text-gray-700 mb-1" htmlFor="medications-input">Pravidelně užívané léky</label>
              <textarea
                id="medications-input"
                value={medications}
                onChange={(e) => setMedications(e.target.value)}
                className="w-full border border-gray-300 rounded p-2"
                placeholder="Název léku a dávkování..."
              />
            </div>
            <div className="flex justify-between pt-4">
              <button
                type="button"
                onClick={() => setStep(2)}
                className="border border-gray-300 px-4 py-2 rounded text-gray-700 hover:bg-gray-50"
              >
                ← Zpět
              </button>
              <button
                type="button"
                onClick={() => setStep(4)}
                className="bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 rounded font-semibold text-sm shadow transition"
              >
                Pokračovat →
              </button>
            </div>
          </div>
        )}

        {step === 4 && (
          <form onSubmit={handleSubmit} className="space-y-4 text-sm">
            <div>
              <label className="block font-medium text-gray-700 mb-1" htmlFor="diet-input">Stravovací omezení / dieta</label>
              <textarea
                id="diet-input"
                value={dietNotes}
                onChange={(e) => setDietNotes(e.target.value)}
                className="w-full border border-gray-300 rounded p-2"
                placeholder="Např. vegetarián, bezlepková dieta, bez laktózy..."
              />
            </div>
            <div className="bg-emerald-50 border border-emerald-200 p-4 rounded text-xs text-emerald-900 space-y-1">
              <p><strong>Shrnutí registrace:</strong></p>
              <p>Jméno: {firstName} {lastName}</p>
              <p>Role: {role}</p>
              <p>E-mail: {email}</p>
            </div>
            <div className="flex justify-between pt-4">
              <button
                type="button"
                onClick={() => setStep(3)}
                className="border border-gray-300 px-4 py-2 rounded text-gray-700 hover:bg-gray-50"
              >
                ← Zpět
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="bg-emerald-600 hover:bg-emerald-700 text-white px-6 py-2 rounded font-semibold text-sm shadow transition disabled:opacity-50"
              >
                {submitting ? 'Odesílám...' : 'Odeslat závaznou registraci'}
              </button>
            </div>
          </form>
        )}

        {step === 5 && successReg && (
          <div className="text-center space-y-4 py-6">
            <div className="w-16 h-16 bg-emerald-100 text-emerald-700 rounded-full flex items-center justify-center mx-auto text-3xl font-bold">
              ✓
            </div>
            <h4 className="text-xl font-bold text-emerald-900">Registrace byla úspěšně vytvořena!</h4>
            <p className="text-sm text-gray-600">
              Váš unikátní identifikační kód registrace (US-F3.1):
            </p>
            <div className="inline-block bg-amber-100 border-2 border-dashed border-amber-400 text-amber-900 px-6 py-3 rounded-lg text-2xl font-mono font-bold tracking-widest shadow-inner">
              {successReg.code}
            </div>
            <p className="text-xs text-gray-500">
              Tento kód si prosím uschovejte pro identifikaci na akci.
            </p>
            <div className="pt-4">
              <button
                onClick={() => {
                  onClose();
                  onSuccess();
                }}
                className="bg-emerald-600 hover:bg-emerald-700 text-white px-6 py-2 rounded font-semibold text-sm shadow transition"
              >
                Zavřít a přejít na detail
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
