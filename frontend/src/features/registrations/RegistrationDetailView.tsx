import React, { useState, useEffect } from 'react';
import { useAuth } from '../auth/AuthContext';
import { getMyRegistration, patchMyRegistration, RegistrationPatchInput } from '../../api/registrations';
import { getEvents, EventItem } from '../../api/events';

interface RegistrationDetailViewProps {
  preselectedEventId?: string;
}

export function RegistrationDetailView({ preselectedEventId }: RegistrationDetailViewProps) {
  const { user } = useAuth();
  const [events, setEvents] = useState<EventItem[]>([]);
  const [selectedEventId, setSelectedEventId] = useState<string>(preselectedEventId || '');
  const [currentEvent, setCurrentEvent] = useState<EventItem | null>(null);
  const [registration, setRegistration] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Edit mode
  const [isEditing, setIsEditing] = useState(false);
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [birthDate, setBirthDate] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [conditions, setConditions] = useState('');
  const [allergies, setAllergies] = useState('');
  const [medications, setMedications] = useState('');
  const [dietNotes, setDietNotes] = useState('');
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [patchError, setPatchError] = useState<string | null>(null);

  useEffect(() => {
    getEvents().then((res) => {
      setEvents(res.items);
      if (!selectedEventId && res.items.length > 0) {
        setSelectedEventId(preselectedEventId || res.items[0].id);
      }
    });
  }, [preselectedEventId]);

  useEffect(() => {
    if (!selectedEventId) return;
    const ev = events.find((e) => e.id === selectedEventId);
    setCurrentEvent(ev || null);
  }, [selectedEventId, events]);

  useEffect(() => {
    if (!selectedEventId || !user) {
      setRegistration(null);
      return;
    }
    setLoading(true);
    setError(null);
    getMyRegistration(selectedEventId)
      .then((data) => {
        setRegistration(data);
        setFirstName(data.data?.basic?.firstName || '');
        setLastName(data.data?.basic?.lastName || '');
        setBirthDate(data.data?.basic?.birthDate || '');
        setEmail(data.data?.contact?.email || '');
        setPhone(data.data?.contact?.phone || '');
        setConditions(data.data?.health?.conditions || '');
        setAllergies(data.data?.health?.allergies || '');
        setMedications(data.data?.health?.medications || '');
        setDietNotes(data.data?.diet?.notes || '');
      })
      .catch(() => {
        setRegistration(null);
        setError('Pro tuto vybranou akci nemáte evidovanou registraci.');
      })
      .finally(() => {
        setLoading(false);
      });
  }, [selectedEventId, user]);

  const handlePatch = async (e: React.FormEvent) => {
    e.preventDefault();
    setPatchError(null);
    setSuccessMsg(null);

    if (birthDate) {
      const bDate = new Date(birthDate);
      if (bDate > new Date()) {
        setPatchError('Datum narození musí být v minulosti.');
        return;
      }
    }

    const payload: RegistrationPatchInput = {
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

    try {
      const updated = await patchMyRegistration(selectedEventId, payload);
      setRegistration(updated);
      setIsEditing(false);
      setSuccessMsg('Registrace byla úspěšně aktualizována.');
    } catch (err: any) {
      let msg = err.message || 'Aktualizace se nezdařila.';
      if (err.code === 'LEADER_MUST_BE_ADULT') {
        msg = 'Vedoucí oddílu/družiny musí být dospělý (LEADER_MUST_BE_ADULT).';
      }
      setPatchError(msg);
    }
  };

  const now = new Date();
  const regClosesAt = currentEvent ? new Date(currentEvent.registrationClosesAt) : null;
  const regOpensAt = currentEvent ? new Date(currentEvent.registrationOpensAt) : null;
  const isRegOpen = currentEvent && regOpensAt && regClosesAt && now >= regOpensAt && now <= regClosesAt;

  return (
    <div className="bg-white p-6 rounded-lg shadow-sm border border-gray-200">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-6 gap-4">
        <h3 className="text-xl font-bold text-gray-900">Detail vlastní registrace (US-F3.2, F2.4)</h3>
        {!preselectedEventId && (
          <div className="w-full md:w-auto">
            <label className="block text-xs font-semibold text-gray-600 mb-1">Vyberte akci:</label>
            <select
              value={selectedEventId}
              onChange={(e) => setSelectedEventId(e.target.value)}
              className="border border-gray-300 rounded p-2 text-sm bg-white w-full md:w-64"
            >
              {events.map((ev) => (
                <option key={ev.id} value={ev.id}>
                  {ev.name}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {loading ? (
        <p className="text-gray-600 text-sm">Načítám registraci...</p>
      ) : error ? (
        <div className="p-4 bg-amber-50 text-amber-800 text-sm rounded border border-amber-200">
          {error}
        </div>
      ) : registration ? (
        <div>
          <div className="bg-emerald-50 border border-emerald-200 p-4 rounded-lg mb-6 flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
            <div>
              <span className="text-xs font-bold uppercase tracking-wider text-emerald-800">Unikátní registrační kód:</span>
              <p className="text-3xl font-extrabold text-emerald-950 font-mono tracking-widest">{registration.code}</p>
            </div>
            <div className="text-sm space-y-1">
              <p>
                <strong>Status:</strong>{' '}
                {registration.status === 'awaiting_group' ? (
                  <span className="px-2 py-0.5 bg-amber-200 text-amber-900 rounded font-bold text-xs">Čeká na skupinu</span>
                ) : (
                  <span className="px-2 py-0.5 bg-emerald-200 text-emerald-900 rounded font-medium text-xs">Dokončeno (completed)</span>
                )}
              </p>
              <p><strong>Věk na akce:</strong> {registration.ageAtEventStart} let ({registration.isMinor ? 'Nezletilý' : 'Dospělý'})</p>
              {registration.blockingReasons && registration.blockingReasons.length > 0 && (
                <p className="text-red-700"><strong>Blokování:</strong> {registration.blockingReasons.join(', ')}</p>
              )}
            </div>
          </div>

          {successMsg && (
            <div className="mb-4 p-3 bg-emerald-100 text-emerald-800 text-sm rounded">
              {successMsg}
            </div>
          )}

          {!isEditing ? (
            <div className="space-y-6">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-sm">
                <div className="border border-gray-200 p-4 rounded bg-gray-50">
                  <h4 className="font-bold text-gray-900 mb-2 border-b pb-1">Základní údaje</h4>
                  <p><strong>Jméno a příjmení:</strong> {registration.data?.basic?.firstName} {registration.data?.basic?.lastName}</p>
                  <p><strong>Datum narození:</strong> {registration.data?.basic?.birthDate}</p>
                  <p><strong>Role:</strong> {registration.roles?.join(', ')}</p>
                </div>
                <div className="border border-gray-200 p-4 rounded bg-gray-50">
                  <h4 className="font-bold text-gray-900 mb-2 border-b pb-1">Kontaktní údaje</h4>
                  <p><strong>E-mail:</strong> {registration.data?.contact?.email}</p>
                  <p><strong>Telefon:</strong> {registration.data?.contact?.phone || 'Neuvedeno'}</p>
                </div>
                <div className="border border-gray-200 p-4 rounded bg-gray-50">
                  <h4 className="font-bold text-gray-900 mb-2 border-b pb-1">Zdravotní údaje</h4>
                  <p><strong>Zdravotní omezení:</strong> {registration.data?.health?.conditions || 'Žádná'}</p>
                  <p><strong>Alergie:</strong> {registration.data?.health?.allergies || 'Žádné'}</p>
                  <p><strong>Léky:</strong> {registration.data?.health?.medications || 'Žádné'}</p>
                </div>
                <div className="border border-gray-200 p-4 rounded bg-gray-50">
                  <h4 className="font-bold text-gray-900 mb-2 border-b pb-1">Stravovací údaje</h4>
                  <p><strong>Dieta / poznámky:</strong> {registration.data?.diet?.notes || 'Žádné'}</p>
                </div>
              </div>

              {isRegOpen ? (
                <div className="flex justify-end">
                  <button
                    onClick={() => setIsEditing(true)}
                    className="bg-emerald-600 hover:bg-emerald-700 text-white font-semibold px-4 py-2 rounded text-sm shadow transition"
                  >
                    Upravit údaje registrace (US-F2.4)
                  </button>
                </div>
              ) : (
                <p className="text-xs text-gray-500 italic text-right">Úprava údajů je možná pouze v otevřeném registračním okně.</p>
              )}
            </div>
          ) : (
            <form onSubmit={handlePatch} className="space-y-4 text-sm">
              <h4 className="font-bold text-gray-900 text-base mb-2">Úprava údajů</h4>
              {patchError && (
                <div className="p-3 bg-red-100 text-red-700 rounded text-sm">
                  {patchError}
                </div>
              )}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Jméno</label>
                  <input
                    type="text"
                    required
                    value={firstName}
                    onChange={(e) => setFirstName(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Příjmení</label>
                  <input
                    type="text"
                    required
                    value={lastName}
                    onChange={(e) => setLastName(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Datum narození</label>
                  <input
                    type="date"
                    required
                    max={new Date().toISOString().split('T')[0]}
                    value={birthDate}
                    onChange={(e) => setBirthDate(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block font-medium text-gray-700 mb-1">E-mail</label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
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
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Zdravotní omezení</label>
                  <textarea
                    value={conditions}
                    onChange={(e) => setConditions(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Alergie</label>
                  <textarea
                    value={allergies}
                    onChange={(e) => setAllergies(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Léky</label>
                  <textarea
                    value={medications}
                    onChange={(e) => setMedications(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
                </div>
              </div>

              <div>
                <label className="block font-medium text-gray-700 mb-1">Poznámka ke stravě</label>
                <input
                  type="text"
                  value={dietNotes}
                  onChange={(e) => setDietNotes(e.target.value)}
                  className="w-full border border-gray-300 rounded p-2"
                />
              </div>

              <div className="flex justify-end space-x-3 pt-4">
                <button
                  type="button"
                  onClick={() => setIsEditing(false)}
                  className="px-4 py-2 border border-gray-300 rounded text-gray-700 hover:bg-gray-50"
                >
                  Zrušit
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 bg-emerald-600 text-white rounded hover:bg-emerald-700 font-semibold shadow"
                >
                  Ulož změny
                </button>
              </div>
            </form>
          )}
        </div>
      ) : null}
    </div>
  );
}
