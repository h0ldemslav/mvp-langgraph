import { useState, useEffect } from 'react';
import { getEvents, createEvent, EventItem } from '../../api/events';
import { useAuth } from '../../features/auth/AuthContext';
import { RegistrationModal } from '../../features/registrations/RegistrationModal';
import { RegistrationDetailView } from '../../features/registrations/RegistrationDetailView';

export function EventList() {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [selectedEventForReg, setSelectedEventForReg] = useState<EventItem | null>(null);
  const [selectedEventForDetail, setSelectedEventForDetail] = useState<EventItem | null>(null);
  const [detailRefreshKey, setDetailRefreshKey] = useState(0);

  const [newName, setNewName] = useState('');
  const [newDesc, setNewDesc] = useState('');
  const [newCapacity, setNewCapacity] = useState('100');
  const [newMaxGroupSize, setNewMaxGroupSize] = useState('15');
  const [newStartDate, setNewStartDate] = useState('2025-06-01T09:00');
  const [newEndDate, setNewEndDate] = useState('2025-06-05T17:00');
  const [newRegOpens, setNewRegOpens] = useState('2025-01-01T00:00');
  const [newRegCloses, setNewRegCloses] = useState('2025-06-05T23:59');
  const [formError, setFormError] = useState<string | null>(null);
  const { user } = useAuth();

  const fetchEvents = () => {
    setLoading(true);
    getEvents()
      .then((res) => {
        setEvents(res.items);
      })
      .catch(() => {
        setError('Nepodařilo se načíst seznam akcí.');
      })
      .finally(() => {
        setLoading(false);
      });
  };

  useEffect(() => {
    fetchEvents();
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);

    const start = new Date(newStartDate);
    const end = new Date(newEndDate);
    const regOpens = new Date(newRegOpens);
    const regCloses = new Date(newRegCloses);

    if (start > end) {
      setFormError('Začátek akce (startDate) musí být dříve nebo ve stejný čas jako konec akce.');
      return;
    }
    if (regOpens >= regCloses) {
      setFormError('Začátek registrace (registrationOpensAt) musí být dříve než konec registrace.');
      return;
    }
    if (regCloses > end) {
      setFormError('Konec registrace (registrationClosesAt) nemůže být po konci akce.');
      return;
    }

    try {
      await createEvent({
        name: newName,
        description: newDesc,
        startDate: start.toISOString(),
        endDate: end.toISOString(),
        registrationOpensAt: regOpens.toISOString(),
        registrationClosesAt: regCloses.toISOString(),
        capacity: newCapacity ? parseInt(newCapacity, 10) : null,
        maxGroupSize: newMaxGroupSize ? parseInt(newMaxGroupSize, 10) : null,
        organizerUserIds: user ? [user.id] : ["11111111-1111-4111-8111-111111111111"],
        openRoles: ['participant', 'group_leader'],
      });
      setShowCreateModal(false);
      setNewName('');
      setNewDesc('');
      setFormError(null);
      fetchEvents();
    } catch (err: any) {
      setFormError(err.message || 'Chyba při zakládání akce');
    }
  };

  if (loading) {
    return <div className="p-8 text-center text-gray-600">Načítám akce...</div>;
  }

  if (error) {
    return <div className="p-8 text-center text-red-600">{error}</div>;
  }

  const isAdmin = user && user.roles.includes('admin');
  const now = new Date();

  const renderRegistrationModal = () =>
    selectedEventForReg ? (
      <RegistrationModal
        eventId={selectedEventForReg.id}
        eventName={selectedEventForReg.name}
        isOpen={true}
        onClose={() => setSelectedEventForReg(null)}
        onSuccess={() => {
          setSelectedEventForDetail(selectedEventForReg);
          setDetailRefreshKey((k) => k + 1);
        }}
      />
    ) : null;

  if (selectedEventForDetail) {
    const regClosesAt = new Date(selectedEventForDetail.registrationClosesAt);
    const regOpensAt = new Date(selectedEventForDetail.registrationOpensAt);
    const isRegOpen = now >= regOpensAt && now <= regClosesAt;
    const isBeforeReg = now < regOpensAt;

    return (
      <div className="max-w-7xl mx-auto px-4 py-8">
        <button
          onClick={() => setSelectedEventForDetail(null)}
          className="mb-4 text-emerald-700 hover:text-emerald-900 font-semibold text-sm flex items-center"
        >
          ← Zpět na seznam akcí
        </button>
        <div className="mb-6 bg-white p-6 rounded-lg shadow-sm border border-gray-200">
          <h2 className="text-2xl font-bold text-emerald-900 mb-2">{selectedEventForDetail.name}</h2>
          <p className="text-sm text-gray-600 mb-4">{selectedEventForDetail.description}</p>
          <div className="text-xs text-gray-500 mb-4 space-y-1">
            <p><strong>Registrace od:</strong> {new Date(selectedEventForDetail.registrationOpensAt).toLocaleString('cs-CZ')}</p>
            <p><strong>Registrace do:</strong> {new Date(selectedEventForDetail.registrationClosesAt).toLocaleString('cs-CZ')}</p>
            <p><strong>Max. velikost skupiny (maxGroupSize):</strong> {selectedEventForDetail.maxGroupSize !== undefined && selectedEventForDetail.maxGroupSize !== null ? selectedEventForDetail.maxGroupSize : 'Neomezeno'}</p>
          </div>
          <div className="flex gap-4">
            {isRegOpen ? (
              <button
                onClick={() => {
                  if (!user) {
                    alert('Pro registraci se musíte nejprve přihlásit.');
                    return;
                  }
                  setSelectedEventForReg(selectedEventForDetail);
                }}
                className="bg-emerald-600 hover:bg-emerald-700 text-white font-semibold px-4 py-2 rounded text-sm shadow transition"
              >
                Registrovat se na akci
              </button>
            ) : isBeforeReg ? (
              <span className="inline-block px-3 py-2 bg-blue-100 text-blue-800 font-semibold rounded text-sm">
                Registrace se otevírá {regOpensAt.toLocaleString('cs-CZ')}
              </span>
            ) : (
              <span className="inline-block px-3 py-2 bg-gray-200 text-gray-700 font-semibold rounded text-sm">
                Registrace je uzavřena
              </span>
            )}
          </div>
        </div>
        <RegistrationDetailView
          key={`${selectedEventForDetail.id}-${detailRefreshKey}`}
          preselectedEventId={selectedEventForDetail.id}
        />
        {renderRegistrationModal()}
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto px-4 py-8">
      <div className="mb-6 flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Nadcházející skautské akce</h2>
          <p className="text-sm text-gray-600">Vyberte si akci a přihlaste sebe nebo svou družinu.</p>
        </div>
        {isAdmin && (
          <button
            onClick={() => setShowCreateModal(true)}
            className="bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 rounded text-sm font-semibold shadow transition"
          >
            + Založit novou akci (Admin)
          </button>
        )}
      </div>

      {events.length === 0 ? (
        <div className="bg-white rounded-lg p-8 text-center text-gray-500 shadow-sm border border-gray-200">
          V tuto chvíli nejsou k dispozici žádné akce.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {events.map((ev) => {
            const regOpensAt = new Date(ev.registrationOpensAt);
            const regClosesAt = new Date(ev.registrationClosesAt);
            const isRegOpen = now >= regOpensAt && now <= regClosesAt;
            const isBeforeReg = now < regOpensAt;

            return (
              <div key={ev.id} className="bg-white rounded-lg shadow-sm border border-gray-200 overflow-hidden flex flex-col justify-between hover:shadow-md transition">
                <div className="p-6">
                  <h3 className="text-xl font-bold text-emerald-900 mb-2">{ev.name}</h3>
                  <p className="text-sm text-gray-600 mb-4 line-clamp-3">{ev.description || 'Bez popisu.'}</p>
                  <div className="text-xs text-gray-500 space-y-1">
                    <p><strong>Začátek:</strong> {new Date(ev.startDate).toLocaleDateString('cs-CZ')}</p>
                    <p><strong>Konec:</strong> {new Date(ev.endDate).toLocaleDateString('cs-CZ')}</p>
                    <p><strong>Kapacita:</strong> {ev.capacity !== undefined && ev.capacity !== null ? ev.capacity : 'Neomezeno'}</p>
                    <p><strong>Max. velikost skupiny:</strong> {ev.maxGroupSize !== undefined && ev.maxGroupSize !== null ? ev.maxGroupSize : 'Neomezeno'}</p>
                    <p><strong>Registrace od:</strong> {new Date(ev.registrationOpensAt).toLocaleDateString('cs-CZ')}</p>
                    <p><strong>Registrace do:</strong> {new Date(ev.registrationClosesAt).toLocaleDateString('cs-CZ')}</p>
                  </div>
                </div>
                <div className="bg-gray-50 px-6 py-4 border-t border-gray-100 flex justify-between items-center">
                  {isRegOpen ? (
                    <span className="text-xs font-semibold px-2.5 py-1 bg-emerald-100 text-emerald-800 rounded-full">
                      Registrace otevřena
                    </span>
                  ) : isBeforeReg ? (
                    <span className="text-xs font-semibold px-2.5 py-1 bg-blue-100 text-blue-800 rounded-full">
                      Registrace se otevírá {regOpensAt.toLocaleDateString('cs-CZ')}
                    </span>
                  ) : (
                    <span className="text-xs font-semibold px-2.5 py-1 bg-gray-200 text-gray-700 rounded-full">
                      Registrace uzavřena
                    </span>
                  )}
                  <div className="flex space-x-2">
                    <button
                      onClick={() => setSelectedEventForDetail(ev)}
                      className="text-emerald-700 hover:text-emerald-900 font-medium text-sm"
                    >
                      Detail akce →
                    </button>
                    {isRegOpen && (
                      <button
                        onClick={() => {
                          if (!user) {
                            alert('Pro registraci se musíte nejprve přihlásit.');
                            return;
                          }
                          setSelectedEventForReg(ev);
                        }}
                        className="bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-1 rounded text-xs font-semibold shadow transition"
                      >
                        Registrovat
                      </button>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {renderRegistrationModal()}

      {showCreateModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-50 p-4" role="dialog" aria-modal="true">
          <div className="bg-white rounded-lg shadow-xl max-w-lg w-full p-6">
            <h3 className="text-xl font-bold text-gray-900 mb-4">Založit novou akci (US-F8.1)</h3>
            {formError && (
              <div className="mb-4 p-2 bg-red-100 text-red-700 text-sm rounded">
                {formError}
              </div>
            )}
            <form onSubmit={handleCreate} className="space-y-4 text-sm">
              <div>
                <label className="block font-medium text-gray-700 mb-1">Název akce</label>
                <input
                  type="text"
                  required
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  className="w-full border border-gray-300 rounded p-2"
                />
              </div>
              <div>
                <label className="block font-medium text-gray-700 mb-1">Popis</label>
                <textarea
                  value={newDesc}
                  onChange={(e) => setNewDesc(e.target.value)}
                  className="w-full border border-gray-300 rounded p-2"
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Kapacita akce</label>
                  <input
                    type="number"
                    value={newCapacity}
                    onChange={(e) => setNewCapacity(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                    placeholder="Neomezeno"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Max. velikost skupiny (maxGroupSize)</label>
                  <input
                    type="number"
                    value={newMaxGroupSize}
                    onChange={(e) => setNewMaxGroupSize(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                    placeholder="Neomezeno"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Začátek akce</label>
                  <input
                    type="datetime-local"
                    value={newStartDate}
                    onChange={(e) => setNewStartDate(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Konec akce</label>
                  <input
                    type="datetime-local"
                    value={newEndDate}
                    onChange={(e) => setNewEndDate(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block font-medium text-gray-700 mb-1">Registrace od</label>
                  <input
                    type="datetime-local"
                    value={newRegOpens}
                    onChange={(e) => setNewRegOpens(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
                </div>
                <div>
                  <label className="block font-medium text-gray-700 soub mb-1">Registrace do</label>
                  <input
                    type="datetime-local"
                    value={newRegCloses}
                    onChange={(e) => setNewRegCloses(e.target.value)}
                    className="w-full border border-gray-300 rounded p-2"
                  />
                </div>
              </div>
              <div className="flex justify-end space-x-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="px-4 py-2 border border-gray-300 rounded text-gray-700 hover:bg-gray-50"
                >
                  Zrušit
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 bg-emerald-600 text-white rounded hover:bg-emerald-700"
                >
                  Založit akci
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
