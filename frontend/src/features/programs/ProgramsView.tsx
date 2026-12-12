import { useState, useEffect } from 'react';
import { signupProgram, unsignupProgram, getMySchedule, ProgramItem } from '../../api/programs';
import { getEvents, EventItem } from '../../api/events';
import { useAuth } from '../auth/AuthContext';

export function ProgramsView({ eventId: initialEventId, onOpenLogin }: { eventId?: string; onOpenLogin?: () => void }) {
  const { user } = useAuth();
  const [events, setEvents] = useState<EventItem[]>([]);
  const [selectedEventId, setSelectedEventId] = useState<string>(initialEventId || '11111111-1111-4111-8111-111111111111');
  const [programs, setPrograms] = useState<ProgramItem[]>([]);
  const [schedule, setSchedule] = useState<any[]>([]);
  const [occupancy, setOccupancy] = useState<any>(null);
  const [signupsList, setSignupsList] = useState<{ programId: string; items: any[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'catalog' | 'schedule' | 'occupancy' | 'manage'>('catalog');
  const [filterRole, setFilterRole] = useState<string>('all');
  const [filterFrom, setFilterFrom] = useState<string>('');
  const [filterTo, setFilterTo] = useState<string>('');
  const [sortBy, setSortBy] = useState<string>('startsAt');

  // Selected program detail modal or view
  const [selectedProgramDetail, setSelectedProgramDetail] = useState<ProgramItem | null>(null);

  // New program form state
  const [newProgName, setNewProgName] = useState('');
  const [newProgDesc, setNewProgDesc] = useState('');
  const [newProgStarts, setNewProgStarts] = useState('');
  const [newProgEnds, setNewProgEnds] = useState('');
  const [newProgLocation, setNewProgLocation] = useState('');
  const [newProgCapacity, setNewProgCapacity] = useState(20);
  const [newProgRoles, setNewProgRoles] = useState<string[]>(['participant', 'group_leader']);

  // Editing program state
  const [editingProgramId, setEditingProgramId] = useState<string | null>(null);
  const [editProgName, setEditProgName] = useState('');
  const [editProgDesc, setEditProgDesc] = useState('');
  const [editProgStarts, setEditProgStarts] = useState('');
  const [editProgEnds, setEditProgEnds] = useState('');
  const [editProgLocation, setEditProgLocation] = useState('');
  const [editProgCapacity, setEditProgCapacity] = useState(20);
  const [editProgRoles, setEditProgRoles] = useState<string[]>(['participant', 'group_leader']);

  const loadEvents = async () => {
    try {
      const res = await getEvents();
      setEvents(res.items);
      if (res.items.length > 0 && !res.items.some(e => e.id === selectedEventId)) {
        setSelectedEventId(res.items[0].id);
      }
    } catch (e) {
      // ignore
    }
  };

  const loadData = async () => {
    try {
      setError(null);
      let url = `${(import.meta as any).env?.VITE_API_URL || 'http://localhost:8080/api/v1'}/events/${selectedEventId}/programs?`;
      const params = new URLSearchParams();
      if (filterFrom) params.append('from', new Date(filterFrom).toISOString());
      if (filterTo) params.append('to', new Date(filterTo).toISOString());

      const token = localStorage.getItem('junak_token');
      const headers: Record<string, string> = {};
      if (token) headers['Authorization'] = `Bearer ${token}`;

      const res = await fetch(url + params.toString(), { headers });
      if (!res.ok) throw new Error('Nepodařilo se načíst programy.');
      const progData = await res.json();

      const schedData = user ? await getMySchedule(selectedEventId).catch(() => ({ items: [] })) : { items: [] };

      setPrograms(progData.items);
      setSchedule(schedData.items);

      if (user) {
        const occRes = await fetch(`${(import.meta as any).env?.VITE_API_URL || 'http://localhost:8080/api/v1'}/events/${selectedEventId}/programs/occupancy?sort=${sortBy}`, {
          headers: { Authorization: `Bearer ${token}` }
        });
        if (occRes.ok) {
          const occData = await occRes.json();
          setOccupancy(occData);
        }
      }
    } catch (err: any) {
      setError(translateError(err.message || 'Nepodařilo se načíst programy.'));
    }
  };

  useEffect(() => {
    loadEvents();
  }, []);

  useEffect(() => {
    loadData();
  }, [selectedEventId, user, sortBy, filterFrom, filterTo]);

  const translateError = (msg: string): string => {
    if (msg.includes('REGISTRATION_NOT_COMPLETED') || msg.includes('not completed')) {
      return 'Registrace na akci není dokončena (čeká na skupinu nebo oddíl).';
    }
    if (msg.includes('PROGRAM_SELECTION_CLOSED') || msg.includes('selection window is closed')) {
      return 'Okno pro výběr programů je uzavřeno.';
    }
    if (msg.includes('PROGRAM_TIME_CONFLICT') || msg.includes('time conflict')) {
      return 'Časová kolize s jiným přihlášeným programem.';
    }
    if (msg.includes('PROGRAM_FULL') || msg.includes('is full')) {
      return 'Program je obsazen.';
    }
    if (msg.includes('PROGRAM_NOT_AVAILABLE_FOR_ROLE') || msg.includes('not available for user role')) {
      return 'Program není dostupný pro vaši roli na akci.';
    }
    if (msg.includes('CAPACITY_BELOW_SIGNUPS') || msg.includes('capacity cannot be below')) {
      return 'Kapacitu nelze snížit pod aktuální počet přihlášených účastníků.';
    }
    if (msg.includes('Program must be within event start and end dates') || msg.includes('startDate') || msg.includes('endDate')) {
      return 'Časové rozmezí programu musí spadat do termínu konání akce (od data začátku do data konce).';
    }
    if (msg.includes('Validation Error') || msg.includes('Request validation failed')) {
      return 'Neplatné zadání formuláře. Zkontrolujte prosím vstupní hodnoty.';
    }
    return msg;
  };

  const handleSignup = async (programId: string) => {
    if (!user) {
      if (onOpenLogin) onOpenLogin();
      else setError('Pro přihlášení na program se musíte přihlásit.');
      return;
    }
    try {
      setError(null);
      setSuccessMsg(null);
      await signupProgram(selectedEventId, programId);
      setSuccessMsg('Úspěšně přihlášeno na program!');
      await loadData();
    } catch (err: any) {
      setError(translateError(err.message || err.code || 'Přihlášení na program se nezdařilo.'));
    }
  };

  const handleUnsignup = async (programId: string) => {
    if (!user) return;
    try {
      setError(null);
      setSuccessMsg(null);
      await unsignupProgram(selectedEventId, programId);
      setSuccessMsg('Úspěšně odhlášeno z programu.');
      await loadData();
    } catch (err: any) {
      setError(translateError(err.message || 'Odhlášení se nezdařilo.'));
    }
  };

  const handleCreateProgram = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setError(null);
      setSuccessMsg(null);
      const token = localStorage.getItem('junak_token');
      const API_URL = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8080/api/v1';
      const res = await fetch(`${API_URL}/events/${selectedEventId}/programs`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          name: newProgName,
          description: newProgDesc || undefined,
          startsAt: newProgStarts ? new Date(newProgStarts).toISOString() : new Date().toISOString(),
          endsAt: newProgEnds ? new Date(newProgEnds).toISOString() : new Date(Date.now() + 3600000).toISOString(),
          location: newProgLocation,
          capacity: Number(newProgCapacity),
          availableForRoles: newProgRoles,
        })
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Vytvoření programu se nezdařilo');
      }
      setSuccessMsg('Program byl úspěšně vytvořen.');
      setNewProgName('');
      setNewProgDesc('');
      setNewProgLocation('');
      await loadData();
    } catch (err: any) {
      setError(translateError(err.message));
    }
  };

  const handleUpdateProgram = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingProgramId) return;
    try {
      setError(null);
      setSuccessMsg(null);
      const token = localStorage.getItem('junak_token');
      const API_URL = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8080/api/v1';
      const res = await fetch(`${API_URL}/events/${selectedEventId}/programs/${editingProgramId}`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          name: editProgName,
          description: editProgDesc || undefined,
          startsAt: editProgStarts ? new Date(editProgStarts).toISOString() : undefined,
          endsAt: editProgEnds ? new Date(editProgEnds).toISOString() : undefined,
          location: editProgLocation,
          capacity: Number(editProgCapacity),
          availableForRoles: editProgRoles,
        })
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Úprava programu se nezdařilo');
      }
      setSuccessMsg('Program byl úspěšně upraven.');
      setEditingProgramId(null);
      await loadData();
    } catch (err: any) {
      setError(translateError(err.message));
    }
  };

  const startEditing = (p: ProgramItem) => {
    setEditingProgramId(p.id);
    setEditProgName(p.name);
    setEditProgDesc(p.description || '');
    setEditProgStarts(p.startsAt ? p.startsAt.substring(0, 16) : '');
    setEditProgEnds(p.endsAt ? p.endsAt.substring(0, 16) : '');
    setEditProgLocation(p.location);
    setEditProgCapacity(p.capacity);
    setEditProgRoles(p.availableForRoles);
  };

  const handleDeleteProgram = async (programId: string) => {
    if (!confirm('Opravdu chcete smazat tento program?')) return;
    try {
      const token = localStorage.getItem('junak_token');
      const API_URL = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8080/api/v1';
      const res = await fetch(`${API_URL}/events/${selectedEventId}/programs/${programId}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` }
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Smazání programu se nezdařilo (pouze pořadatel nebo administrátor může mazat programy)');
      }
      setSuccessMsg('Program byl smazán.');
      await loadData();
    } catch (err: any) {
      setError(translateError(err.message));
    }
  };

  const handleFetchSignups = async (programId: string) => {
    try {
      const token = localStorage.getItem('junak_token');
      const API_URL = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8080/api/v1';
      const res = await fetch(`${API_URL}/events/${selectedEventId}/programs/${programId}/signups`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Nemáte oprávnění k zobrazení jmenného seznamu přihlášených (pouze hlavní pořadatel a administrátor).');
      }
      const data = await res.json();
      setSignupsList({ programId, items: data.items });
    } catch (err: any) {
      setError(translateError(err.message));
    }
  };

  const filteredPrograms = programs.filter(p => {
    if (filterRole === 'all') return true;
    return p.availableForRoles.includes(filterRole);
  });

  const isOrganizerOrAdmin = user && (user.roles.includes('admin') || user.roles.includes('organizer') || user.unit?.includes('Praha'));

  return (
    <div className="space-y-6">
      {/* Event selector header */}
      <div className="bg-white p-4 rounded-lg shadow border border-gray-200 flex flex-col sm:flex-row justify-between items-center gap-4">
        <div>
          <h2 className="text-xl font-bold text-emerald-900">Programy akce</h2>
          <p className="text-xs text-gray-600">Vyberte akci pro zobrazení jejích programů a harmonogramu.</p>
        </div>
        <div className="w-full sm:w-auto">
          <label className="block text-xs font-semibold text-gray-700 mb-1">Výběr akce:</label>
          <select
            value={selectedEventId}
            onChange={(e) => setSelectedEventId(e.target.value)}
            className="w-full sm:w-80 border border-gray-300 rounded-md p-2 text-sm bg-white"
          >
            {events.map((ev) => (
              <option key={ev.id} value={ev.id}>{ev.name}</option>
            ))}
          </select>
        </div>
      </div>

      <div className="flex flex-wrap justify-between items-center border-b pb-4 gap-2">
        <div className="flex flex-wrap space-x-2 gap-y-2">
          <button
            onClick={() => setActiveTab('catalog')}
            className={`px-4 py-2 rounded-md text-sm font-medium ${activeTab === 'catalog' ? 'bg-emerald-600 text-white' : 'bg-gray-200 text-gray-700 hover:bg-gray-300'}`}
          >
            Katalog programů
          </button>
          <button
            onClick={() => setActiveTab('schedule')}
            className={`px-4 py-2 rounded-md text-sm font-medium ${activeTab === 'schedule' ? 'bg-emerald-600 text-white' : 'bg-gray-200 text-gray-700 hover:bg-gray-300'}`}
          >
            Můj harmonogram ({schedule.length})
          </button>
          {user && (
            <>
              <button
                onClick={() => setActiveTab('occupancy')}
                className={`px-4 py-2 rounded-md text-sm font-medium ${activeTab === 'occupancy' ? 'bg-emerald-600 text-white' : 'bg-gray-200 text-gray-700 hover:bg-gray-300'}`}
              >
                Obsazenost
              </button>
              <button
                onClick={() => setActiveTab('manage')}
                className={`px-4 py-2 rounded-md text-sm font-medium ${activeTab === 'manage' ? 'bg-emerald-600 text-white' : 'bg-gray-200 text-gray-700 hover:bg-gray-300'}`}
              >
                Správa programů
              </button>
            </>
          )}
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border-l-4 border-red-500 p-4 text-red-700 text-sm flex justify-between items-center" role="alert">
          <span>{error}</span>
          {!user && onOpenLogin && (
            <button onClick={onOpenLogin} className="bg-red-700 text-white px-3 py-1 rounded text-xs hover:bg-red-800">
              Přihlásit se
            </button>
          )}
        </div>
      )}

      {successMsg && (
        <div className="bg-emerald-50 border-l-4 border-emerald-500 p-4 text-emerald-700 text-sm" role="alert">
          {successMsg}
        </div>
      )}

      {activeTab === 'catalog' && (
        <div className="space-y-4">
          <div className="bg-white p-4 rounded-lg shadow border border-gray-200 flex flex-wrap gap-4 items-center justify-between">
            <div className="flex flex-wrap items-center gap-4">
              <div className="flex items-center space-x-2">
                <span className="text-xs font-medium text-gray-700">Filtrovat roli:</span>
                <select
                  value={filterRole}
                  onChange={(e) => setFilterRole(e.target.value)}
                  className="border border-gray-300 rounded p-1 text-xs bg-white"
                >
                  <option value="all">Všechny role</option>
                  <option value="participant">Účastník</option>
                  <option value="group_leader">Vedoucí</option>
                </select>
              </div>
              <div className="flex items-center space-x-2">
                <span className="text-xs font-medium text-gray-700">Od:</span>
                <input
                  type="datetime-local"
                  value={filterFrom}
                  onChange={(e) => setFilterFrom(e.target.value)}
                  className="border border-gray-300 rounded p-1 text-xs"
                />
              </div>
              <div className="flex items-center space-x-2">
                <span className="text-xs font-medium text-gray-700">Do:</span>
                <input
                  type="datetime-local"
                  value={filterTo}
                  onChange={(e) => setFilterTo(e.target.value)}
                  className="border border-gray-300 rounded p-1 text-xs"
                />
              </div>
              {(filterFrom || filterTo) && (
                <button
                  onClick={() => { setFilterFrom(''); setFilterTo(''); }}
                  className="text-xs text-emerald-700 underline"
                >
                  Zrušit filtr
                </button>
              )}
            </div>
            <div className="text-xs text-gray-500">
              Celkem programů: <strong>{filteredPrograms.length}</strong>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {filteredPrograms.length === 0 ? (
              <p className="text-gray-500 col-span-full text-center py-8">Pro tuto akci zatím nejsou vytvořeny žádné programy.</p>
            ) : (
              filteredPrograms.map((p) => {
                const isFull = p.freeSpots === 0;
                return (
                  <div key={p.id} className="bg-white rounded-lg shadow border border-gray-200 p-5 flex flex-col justify-between">
                    <div>
                      <div className="flex justify-between items-start mb-2">
                        <h3
                          onClick={() => setSelectedProgramDetail(p)}
                          className="text-lg font-semibold text-emerald-900 cursor-pointer hover:underline"
                        >
                          {p.name}
                        </h3>
                        <span className={`text-xs px-2 py-1 rounded font-medium ${isFull ? 'bg-red-100 text-red-800' : 'bg-emerald-100 text-emerald-800'}`}>
                          {isFull ? 'Obsazeno' : `Volno: ${p.freeSpots} / ${p.capacity}`}
                        </span>
                      </div>
                      {p.description && <p className="text-sm text-gray-600 mb-4 line-clamp-2">{p.description}</p>}
                      <div className="space-y-1 text-xs text-gray-500 mb-4">
                        <p><strong>Místo:</strong> {p.location}</p>
                        <p><strong>Od:</strong> {new Date(p.startsAt).toLocaleString('cs-CZ')}</p>
                        <p><strong>Do:</strong> {new Date(p.endsAt).toLocaleString('cs-CZ')}</p>
                        {p.availableForRoles.length > 0 && (
                          <p><strong>Pro role:</strong> {p.availableForRoles.join(', ')}</p>
                        )}
                      </div>
                    </div>

                    <div className="flex gap-2">
                      <button
                        onClick={() => setSelectedProgramDetail(p)}
                        className="flex-1 bg-gray-100 hover:bg-gray-200 text-gray-800 font-medium py-2 px-2 rounded text-xs transition"
                      >
                        Detail
                      </button>
                      {!user ? (
                        <button
                          onClick={onOpenLogin}
                          className="flex-2 bg-emerald-600 hover:bg-emerald-700 text-white font-medium py-2 px-3 rounded text-xs transition"
                        >
                          Přihlásit se
                        </button>
                      ) : p.isSignedUp ? (
                        <button
                          onClick={() => handleUnsignup(p.id)}
                          className="flex-2 bg-amber-600 hover:bg-amber-700 text-white font-medium py-2 px-3 rounded text-xs transition"
                        >
                          Odhlásit se
                        </button>
                      ) : (
                        <button
                          onClick={() => handleSignup(p.id)}
                          disabled={isFull}
                          className={`flex-2 font-medium py-2 px-3 rounded text-xs transition ${isFull ? 'bg-gray-300 text-gray-500 cursor-not-allowed' : 'bg-emerald-600 hover:bg-emerald-700 text-white'}`}
                        >
                          {isFull ? 'Program je obsazen' : 'Přihlásit'}
                        </button>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}

      {activeTab === 'schedule' && (
        <div className="bg-white shadow rounded-lg p-6">
          <h3 className="text-lg font-semibold text-gray-900 mb-4">Můj osobní harmonogram</h3>
          {!user ? (
            <p className="text-gray-500 text-sm">Pro zobrazení osobního harmonogramu se musíte přihlásit.</p>
          ) : schedule.length === 0 ? (
            <p className="text-gray-500 text-sm">Zatím nemáte zapsané žádné programy v harmonogramu.</p>
          ) : (
            <div className="space-y-4">
              {schedule.map((item, idx) => (
                <div key={idx} className="border-l-4 border-emerald-600 pl-4 py-3 bg-gray-50 rounded-r-md flex justify-between items-center">
                  <div>
                    <h4
                      onClick={() => {
                        const found = programs.find(p => p.id === item.programId);
                        if (found) setSelectedProgramDetail(found);
                      }}
                      className="font-semibold text-emerald-900 cursor-pointer hover:underline text-base"
                    >
                      {item.name}
                    </h4>
                    <p className="text-xs text-gray-600"><strong>Místo:</strong> {item.location}</p>
                    <p className="text-xs text-gray-600">
                      {new Date(item.startsAt).toLocaleString('cs-CZ')} – {new Date(item.endsAt).toLocaleString('cs-CZ')}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <button
                      onClick={() => {
                        const found = programs.find(p => p.id === item.programId);
                        if (found) setSelectedProgramDetail(found);
                      }}
                      className="bg-gray-200 hover:bg-gray-300 text-gray-800 text-xs px-3 py-1 rounded font-medium"
                    >
                      Detail
                    </button>
                    <button
                      onClick={() => handleUnsignup(item.programId)}
                      className="bg-red-100 hover:bg-red-200 text-red-700 text-xs px-3 py-1 rounded font-medium"
                    >
                      Odhlásit
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTab === 'occupancy' && occupancy && (
        <div className="bg-white shadow rounded-lg p-6 space-y-6">
          <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
            <div>
              <h3 className="text-lg font-semibold text-gray-900">Přehled obsazenosti programů</h3>
              <p className="text-xs text-gray-500">Celkem programů: {occupancy.totals.programCount} | Celková kapacita: {occupancy.totals.capacity} | Přihlášeno: {occupancy.totals.signedUpCount}</p>
            </div>
            <div className="flex items-center space-x-2">
              <span className="text-xs font-medium text-gray-700">Řadit podle:</span>
              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                className="border border-gray-300 rounded p-1 text-xs bg-white"
              >
                <option value="startsAt">Začátek (vzestupně)</option>
                <option value="-startsAt">Začátek (sestupně)</option>
                <option value="fillRate">Naplněnost (vzestupně)</option>
                <option value="-fillRate">Naplněnost (sestupně)</option>
              </select>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-200 text-sm">
              <thead className="bg-gray-50 text-xs uppercase text-gray-500">
                <tr>
                  <th className="px-4 py-3 text-left">Název</th>
                  <th className="px-4 py-3 text-left">Místo</th>
                  <th className="px-4 py-3 text-left">Začátek</th>
                  <th className="px-4 py-3 text-center">Kapacita</th>
                  <th className="px-4 py-3 text-center">Přihlášeno</th>
                  <th className="px-4 py-3 text-center">Zaplněnost</th>
                  <th className="px-4 py-3 text-right">Akce</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {occupancy.items.map((item: any) => (
                  <tr key={item.programId} className="hover:bg-gray-50">
                    <td className="px-4 py-3 font-medium text-gray-900">{item.name}</td>
                    <td className="px-4 py-3 text-gray-600">{item.location}</td>
                    <td className="px-4 py-3 text-gray-600">{new Date(item.startsAt).toLocaleString('cs-CZ')}</td>
                    <td className="px-4 py-3 text-center">{item.capacity}</td>
                    <td className="px-4 py-3 text-center">{item.signedUpCount}</td>
                    <td className="px-4 py-3 text-center font-semibold text-emerald-700">{Math.round(item.fillRate * 100)} %</td>
                    <td className="px-4 py-3 text-right">
                      {isOrganizerOrAdmin && (
                        <button
                          onClick={() => handleFetchSignups(item.programId)}
                          className="bg-emerald-100 hover:bg-emerald-200 text-emerald-800 text-xs px-3 py-1 rounded font-medium"
                        >
                          Seznam účastníků
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {signupsList && (
            <div className="mt-6 border-t pt-4 bg-gray-50 p-4 rounded-md">
              <div className="flex justify-between items-center mb-3">
                <h4 className="font-semibold text-gray-800 text-sm">Seznam přihlášených účastníků (Kód / Jméno)</h4>
                <button onClick={() => setSignupsList(null)} className="text-xs text-gray-500 hover:text-gray-700">Zavřít</button>
              </div>
              {signupsList.items.length === 0 ? (
                <p className="text-xs text-gray-500">Na tento program ještě nikdo není přihlášen.</p>
              ) : (
                <ul className="space-y-1 text-xs">
                  {signupsList.items.map((s: any) => (
                    <li key={s.registrationId} className="bg-white p-2 rounded shadow-sm flex justify-between">
                      <span><strong>{s.code}</strong> – {s.firstName} {s.lastName}</span>
                      <span className="text-gray-400">{new Date(s.signedUpAt).toLocaleString('cs-CZ')}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      )}

      {activeTab === 'manage' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="bg-white shadow rounded-lg p-6 lg:col-span-1">
            <h3 className="text-md font-semibold text-gray-900 mb-4">
              {editingProgramId ? 'Upravit program' : 'Vytvořit nový program'}
            </h3>
            {editingProgramId ? (
              <form onSubmit={handleUpdateProgram} className="space-y-3 text-xs">
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Název programu:</label>
                  <input
                    type="text"
                    required
                    maxLength={200}
                    value={editProgName}
                    onChange={(e) => setEditProgName(e.target.value)}
                    className="w-full border rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Popis:</label>
                  <textarea
                    maxLength={2000}
                    value={editProgDesc}
                    onChange={(e) => setEditProgDesc(e.target.value)}
                    className="w-full border rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Začátek:</label>
                  <input
                    type="datetime-local"
                    value={editProgStarts}
                    onChange={(e) => setEditProgStarts(e.target.value)}
                    className="w-full border rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Konec:</label>
                  <input
                    type="datetime-local"
                    value={editProgEnds}
                    onChange={(e) => setEditProgEnds(e.target.value)}
                    className="w-full border rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Místo:</label>
                  <input
                    type="text"
                    required
                    maxLength={200}
                    value={editProgLocation}
                    onChange={(e) => setEditProgLocation(e.target.value)}
                    className="w-full border rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Kapacita:</label>
                  <input
                    type="number"
                    required
                    min={1}
                    value={editProgCapacity}
                    onChange={(e) => setEditProgCapacity(Number(e.target.value))}
                    className="w-full border rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Dostupné pro role:</label>
                  <div className="flex space-x-4">
                    <label className="flex items-center space-x-1">
                      <input
                        type="checkbox"
                        checked={editProgRoles.includes('participant')}
                        onChange={(e) => {
                          if (e.target.checked) setEditProgRoles([...editProgRoles, 'participant']);
                          else setEditProgRoles(editProgRoles.filter(r => r !== 'participant'));
                        }}
                      />
                      <span>participant</span>
                    </label>
                    <label className="flex items-center space-x-1">
                      <input
                        type="checkbox"
                        checked={editProgRoles.includes('group_leader')}
                        onChange={(e) => {
                          if (e.target.checked) setEditProgRoles([...editProgRoles, 'group_leader']);
                          else setEditProgRoles(editProgRoles.filter(r => r !== 'group_leader'));
                        }}
                      />
                      <span>group_leader</span>
                    </label>
                  </div>
                </div>
                <div className="flex gap-2 pt-2">
                  <button
                    type="submit"
                    className="flex-1 bg-emerald-600 hover:bg-emerald-700 text-white font-semibold py-2 rounded"
                  >
                    Uložit změny
                  </button>
                  <button
                    type="button"
                    onClick={() => setEditingProgramId(null)}
                    className="bg-gray-300 hover:bg-gray-400 text-gray-800 font-semibold py-2 px-3 rounded"
                  >
                    Zrušit
                  </button>
                </div>
              </form>
            ) : (
              <form onSubmit={handleCreateProgram} className="space-y-3 text-xs">
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Název programu:</label>
                  <input
                    type="text"
                    required
                    maxLength={200}
                    value={newProgName}
                    onChange={(e) => setNewProgName(e.target.value)}
                    placeholder="Např. Šifrovací hra"
                    className="w-full border rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Popis:</label>
                  <textarea
                    maxLength={2000}
                    value={newProgDesc}
                    onChange={(e) => setNewProgDesc(e.target.value)}
                    placeholder="Volitelný popis"
                    className="w-full border rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Začátek:</label>
                  <input
                    type="datetime-local"
                    required
                    value={newProgStarts}
                    onChange={(e) => setNewProgStarts(e.target.value)}
                    className="w-full border rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Konec:</label>
                  <input
                    type="datetime-local"
                    required
                    value={newProgEnds}
                    onChange={(e) => setNewProgEnds(e.target.value)}
                    className="w-full border rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Místo:</label>
                  <input
                    type="text"
                    required
                    maxLength={200}
                    value={newProgLocation}
                    onChange={(e) => setNewProgLocation(e.target.value)}
                    placeholder="Např. Hlavní sál"
                    className="w-full border rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Kapacita:</label>
                  <input
                    type="number"
                    required
                    min={1}
                    value={newProgCapacity}
                    onChange={(e) => setNewProgCapacity(Number(e.target.value))}
                    className="w-full border rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Dostupné pro role:</label>
                  <div className="flex space-x-4">
                    <label className="flex items-center space-x-1">
                      <input
                        type="checkbox"
                        checked={newProgRoles.includes('participant')}
                        onChange={(e) => {
                          if (e.target.checked) setNewProgRoles([...newProgRoles, 'participant']);
                          else setNewProgRoles(newProgRoles.filter(r => r !== 'participant'));
                        }}
                      />
                      <span>participant</span>
                    </label>
                    <label className="flex items-center space-x-1">
                      <input
                        type="checkbox"
                        checked={newProgRoles.includes('group_leader')}
                        onChange={(e) => {
                          if (e.target.checked) setNewProgRoles([...newProgRoles, 'group_leader']);
                          else setNewProgRoles(newProgRoles.filter(r => r !== 'group_leader'));
                        }}
                      />
                      <span>group_leader</span>
                    </label>
                  </div>
                </div>
                <button
                  type="submit"
                  className="w-full bg-emerald-600 hover:bg-emerald-700 text-white font-semibold py-2 rounded transition"
                >
                  Vytvořit program
                </button>
              </form>
            )}
          </div>

          <div className="bg-white shadow rounded-lg p-6 lg:col-span-2">
            <h3 className="text-md font-semibold text-gray-900 mb-4">Existující programy akce ({programs.length})</h3>
            <div className="space-y-3">
              {programs.map((p) => (
                <div key={p.id} className="border p-3 rounded flex justify-between items-center text-xs bg-gray-50">
                  <div>
                    <h4 className="font-semibold text-emerald-900 text-sm">{p.name}</h4>
                    <p className="text-gray-600">{p.location} • {new Date(p.startsAt).toLocaleString('cs-CZ')} (Kapacita: {p.capacity}, Přihlášeno: {p.signedUpCount})</p>
                  </div>
                  <div className="flex gap-2">
                    <button
                      onClick={() => startEditing(p)}
                      className="bg-blue-100 hover:bg-blue-200 text-blue-800 px-3 py-1 rounded font-medium"
                    >
                      Upravit
                    </button>
                    <button
                      onClick={() => handleDeleteProgram(p.id)}
                      className="bg-red-100 hover:bg-red-200 text-red-700 px-3 py-1 rounded font-medium"
                    >
                      Smazat
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Program Detail Modal */}
      {selectedProgramDetail && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-lg shadow-lg max-w-lg w-full p-6 space-y-4">
            <div className="flex justify-between items-start">
              <h3 className="text-xl font-bold text-emerald-900">{selectedProgramDetail.name}</h3>
              <button
                onClick={() => setSelectedProgramDetail(null)}
                className="text-gray-400 hover:text-gray-600 font-bold text-lg"
              >
                &times;
              </button>
            </div>
            {selectedProgramDetail.description && (
              <p className="text-sm text-gray-700">{selectedProgramDetail.description}</p>
            )}
            <div className="space-y-2 text-xs text-gray-600 border-t border-b py-3">
              <p><strong>Místo konání:</strong> {selectedProgramDetail.location}</p>
              <p><strong>Začátek:</strong> {new Date(selectedProgramDetail.startsAt).toLocaleString('cs-CZ')}</p>
              <p><strong>Konec:</strong> {new Date(selectedProgramDetail.endsAt).toLocaleString('cs-CZ')}</p>
              <p><strong>Kapacita:</strong> {selectedProgramDetail.capacity}</p>
              <p><strong>Přihlášeno:</strong> {selectedProgramDetail.signedUpCount}</p>
              <p><strong>Volná místa:</strong> {selectedProgramDetail.freeSpots}</p>
              {selectedProgramDetail.availableForRoles.length > 0 && (
                <p><strong>Dostupné pro role:</strong> {selectedProgramDetail.availableForRoles.join(', ')}</p>
              )}
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                onClick={() => setSelectedProgramDetail(null)}
                className="bg-gray-200 hover:bg-gray-300 text-gray-800 text-xs px-4 py-2 rounded font-medium"
              >
                Zavřít
              </button>
              {user && (
                selectedProgramDetail.isSignedUp ? (
                  <button
                    onClick={() => {
                      handleUnsignup(selectedProgramDetail.id);
                      setSelectedProgramDetail(null);
                    }}
                    className="bg-amber-600 hover:bg-amber-700 text-white text-xs px-4 py-2 rounded font-medium"
                  >
                    Odhlásit se
                  </button>
                ) : (
                  <button
                    onClick={() => {
                      handleSignup(selectedProgramDetail.id);
                      setSelectedProgramDetail(null);
                    }}
                    disabled={selectedProgramDetail.freeSpots === 0}
                    className={`text-xs px-4 py-2 rounded font-medium ${selectedProgramDetail.freeSpots === 0 ? 'bg-gray-300 text-gray-500 cursor-not-allowed' : 'bg-emerald-600 hover:bg-emerald-700 text-white'}`}
                  >
                    {selectedProgramDetail.freeSpots === 0 ? 'Program je obsazen' : 'Přihlásit'}
                  </button>
                )
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
