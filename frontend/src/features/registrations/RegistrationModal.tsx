import React, { useState, useEffect } from 'react';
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
  const { user, prefill } = useAuth();
  const [role, setRole] = useState<'participant' | 'group_leader'>('participant');
  const [groupCode, setGroupCode] = useState('');
  
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [birthDate, setBirthDate] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  
  const [conditions, setConditions] = useState('');
  const [allergies, setAllergies] = useState('');
  const [medications, setMedications] = useState('');
  const [dietNotes, setDietNotes] = useState('');

  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [successData, setSuccessData] = useState<any>(null);

  useEffect(() => {
    if (user) {
      setFirstName(user.firstName || '');
      setLastName(user.lastName || '');
      if (user.birthDate) {
        setBirthDate(user.birthDate);
      }
      setEmail(user.email || '');
      setPhone(user.phone || '');
    }
    if (prefill) {
      if (prefill.basic) {
        if (prefill.basic.firstName) setFirstName(prefill.basic.firstName);
        if (prefill.basic.lastName) setLastName(prefill.basic.lastName);
        if (prefill.basic.birthDate) setBirthDate(prefill.basic.birthDate);
      }
      if (prefill.contact) {
        if (prefill.contact.email) setEmail(prefill.contact.email);
        if (prefill.contact.phone) setPhone(prefill.contact.phone);
      }
    }
  }, [user, prefill]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setFieldErrors({});

    if (!birthDate) {
      setFieldErrors(prev => ({ ...prev, 'data.basic.birthDate': 'Datum narození je povinné.' }));
      return;
    }
    const bDate = new Date(birthDate);
    if (bDate > new Date()) {
      setFieldErrors(prev => ({ ...prev, 'data.basic.birthDate': 'Datum narození musí být v minulosti (nemůže být v budoucnosti).' }));
      return;
    }

    if (phone) {
      const phoneRegex = /^\+?[0-9 ]{9,20}$/;
      if (!phoneRegex.test(phone)) {
        setFieldErrors(prev => ({ ...prev, 'data.contact.phone': 'Neplatný formát telefonního čísla (vyžadováno např. +420123456789, 9 až 20 znaků).' }));
        return;
      }
    }

    setLoading(true);
    try {
      const payload = {
        role,
        groupCode: groupCode ? groupCode.trim().toUpperCase() : null,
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
          },
        },
      };

      const result = await createRegistration(eventId, payload);
      setSuccessData(result);
    } catch (err: any) {
      let msg = err.message || 'Nastala chyba při registraci.';
      if (err.code === 'REGISTRATION_CLOSED') msg = 'Registrace na tuto akci je uzavřena (REGISTRATION_CLOSED).';
      else if (err.code === 'EVENT_FULL') msg = 'Kapacita akce je naplněna (EVENT_FULL).';
      else if (err.code === 'ALREADY_REGISTERED') msg = 'Uživatel je již na tuto akci registrován (ALREADY_REGISTERED).';
      else if (err.code === 'LEADER_MUST_BE_ADULT') msg = 'Vedoucí oddílu/družiny musí být dospělý (LEADER_MUST_BE_ADULT).';
      else if (err.code === 'GROUP_CODE_INVALID') msg = 'Zadaný kód skupiny je neplatný.';
      else if (err.code === 'GROUP_FULL') msg = 'Zadaná skupina je již plná.';
      else if (err.errors && Array.isArray(err.errors)) {
        const fErrs: Record<string, string> = {};
        err.errors.forEach((e: any) => {
          let fieldMsg = e.message;
          if (e.field?.includes('phone') || e.code === 'PATTERN') {
            fieldMsg = 'Neplatný formát telefonního čísla (zadejte např. +420123456789).';
          } else if (e.field?.includes('birthDate')) {
            fieldMsg = 'Datum narození musí být v minulosti.';
          }
          fErrs[e.field] = fieldMsg;
        });
        setFieldErrors(fErrs);
        msg = 'Prosím opravte chyby ve formuláři.';
      }
      setErrorMsg(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-50 p-4 overflow-y-auto" role="dialog" aria-modal="true">
      <div className="bg-white rounded-lg shadow-xl max-w-2xl w-full p-6 max-h-[90vh] overflow-y-auto">
        <div className="flex justify-between items-center mb-4 border-b pb-3">
          <div>
            <h3 className="text-xl font-bold text-emerald-900">Registrace na akci</h3>
            <p className="text-sm text-gray-600">{eventName}</p>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 font-bold text-xl">&times;</button>
        </div>

        {successData ? (
          <div className="text-center py-6 space-y-4">
            <div className="w-16 h-16 bg-emerald-100 text-emerald-700 rounded-full flex items-center justify-center mx-auto text-2xl font-bold">✓</div>
            <h4 className="text-2xl font-bold text-emerald-900">Registrace byla úspěšně vytvořena!</h4>
            <p className="text-sm text-gray-600">Váš unikátní identifikační kód registrace (US-F3.1):</p>
            <div className="bg-emerald-50 border border-emerald-200 p-4 rounded-lg inline-block">
              <span className="text-3xl font-extrabold text-emerald-950 font-mono tracking-widest">{successData.code}</span>
            </div>
            {successData.status === 'awaiting_group' && (
              <div className="p-3 bg-amber-50 border border-amber-200 text-amber-900 text-xs rounded font-medium">
                Čeká na skupinu (Nezletilý účastník bez přiřazeného oddílu). Můžete se později připojit kódem v záložce oddílů.
              </div>
            )}
            {successData.status === 'completed' && successData.groupId && (
              <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-950 text-xs rounded font-medium">
                Úspěšně zařazeni do skupiny/oddílu.
              </div>
            )}
            <div className="pt-4 flex justify-center space-x-3">
              <button
                onClick={() => {
                  onSuccess();
                  onClose();
                }}
                className="bg-emerald-600 hover:bg-emerald-700 text-white font-semibold px-6 py-2 rounded shadow transition text-sm"
              >
                Zobrazit detail v profilu
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-6 text-sm">
            {errorMsg && (
              <div className="p-3 bg-red-100 text-red-700 rounded text-sm font-medium">
                {errorMsg}
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block font-medium text-gray-700 mb-1">Role na akce *</label>
                <select
                  value={role}
                  onChange={(e: any) => setRole(e.target.value)}
                  className="w-full border border-gray-300 rounded p-2 bg-white"
                >
                  <option value="participant">Účastník (participant)</option>
                  <option value="group_leader">Vůdce skupiny (group_leader)</option>
                </select>
              </div>
              <div>
                <label className="block font-medium text-gray-700 mb-1">Kód skupiny (nepovinné)</label>
                <input
                  type="text"
                  maxLength={6}
                  value={groupCode}
                  onChange={(e) => setGroupCode(e.target.value.toUpperCase())}
                  placeholder="Např. A2B3C4"
                  className="w-full border border-gray-300 rounded p-2 uppercase font-mono"
                />
              </div>
            </div>

            {/* Základní údaje */}
            <div className="border-t pt-4">
              <h4 className="font-bold text-gray-900 mb-3">1. Základní údaje</h4>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Jméno *</label>
                  <input
                    type="text"
                    required
                    value={firstName}
                    onChange={(e) => setFirstName(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
                  {fieldErrors['data.basic.firstName'] && <p className="text-xs text-red-600 mt-1">{fieldErrors['data.basic.firstName']}</p>}
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Příjmení *</label>
                  <input
                    type="text"
                    required
                    value={lastName}
                    onChange={(e) => setLastName(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
                  {fieldErrors['data.basic.lastName'] && <p className="text-xs text-red-600 mt-1">{fieldErrors['data.basic.lastName']}</p>}
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Datum narození *</label>
                  <input
                    type="date"
                    required
                    max={new Date().toISOString().split('T')[0]}
                    value={birthDate}
                    onChange={(e) => setBirthDate(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
                  {fieldErrors['data.basic.birthDate'] && <p className="text-xs text-red-600 mt-1">{fieldErrors['data.basic.birthDate']}</p>}
                </div>
              </div>
            </div>

            {/* Kontaktní údaje */}
            <div className="border-t pt-4">
              <h4 className="font-bold text-gray-900 mb-3">2. Kontaktní údaje</h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block font-medium text-gray-700 mb-1">E-mail *</label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
                  {fieldErrors['data.contact.email'] && <p className="text-xs text-red-600 mt-1">{fieldErrors['data.contact.email']}</p>}
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Telefon</label>
                  <input
                    type="text"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="+420..."
                    className="w-full border border-gray-300 rounded p-2"
                  />
                  {fieldErrors['data.contact.phone'] && <p className="text-xs text-red-600 mt-1">{fieldErrors['data.contact.phone']}</p>}
                </div>
              </div>
            </div>

            {/* Zdravotní údaje */}
            <div className="border-t pt-4">
              <h4 className="font-bold text-gray-900 mb-3">3. Zdravotní údaje</h4>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Zdravotní omezení</label>
                  <textarea
                    value={conditions}
                    onChange={(e) => setConditions(e.target.value)}
                    placeholder="Např. astma..."
                    className="w-full border border-gray-300 rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Alergie</label>
                  <textarea
                    value={allergies}
                    onChange={(e) => setAllergies(e.target.value)}
                    placeholder="Např. penicilin..."
                    className="w-full border border-gray-300 rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Léky</label>
                  <textarea
                    value={medications}
                    onChange={(e) => setMedications(e.target.value)}
                    placeholder="Pravidelně užívané léky..."
                    className="w-full border border-gray-300 rounded p-2"
                  />
                </div>
              </div>
            </div>

            {/* Stravovací údaje */}
            <div className="border-t pt-4">
              <h4 className="font-bold text-gray-900 mb-3">4. Stravovací údaje</h4>
              <div>
                <label className="block font-medium text-gray-700 mb-1">Dieta / stravovací omezení</label>
                <input
                  type="text"
                  value={dietNotes}
                  onChange={(e) => setDietNotes(e.target.value)}
                  placeholder="Např. bezlepková dieta, vegetariánství..."
                  className="w-full border border-gray-300 rounded p-2"
                />
              </div>
            </div>

            <div className="flex justify-end space-x-3 pt-4 border-t">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 border border-gray-300 rounded text-gray-700 hover:bg-gray-50"
              >
                Zrušit
              </button>
              <button
                type="submit"
                disabled={loading}
                className="px-6 py-2 bg-emerald-600 text-white rounded hover:bg-emerald-700 font-semibold shadow disabled:opacity-50"
              >
                {loading ? 'Odesílám...' : 'Odeslat registraci'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
