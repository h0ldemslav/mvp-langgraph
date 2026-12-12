import { useState, useEffect } from 'react';
import { getPrograms, signupProgram, unsignupProgram, getMySchedule, ProgramItem } from '../../api/programs';

export function ProgramsView({ eventId }: { eventId: string }) {
  const [programs, setPrograms] = useState<ProgramItem[]>([]);
  const [schedule, setSchedule] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'catalog' | 'schedule'>('catalog');

  const loadData = async () => {
    try {
      setLoading(true);
      setError(null);
      const [progData, schedData] = await Promise.all([
        getPrograms(eventId),
        getMySchedule(eventId).catch(() => ({ items: [] })),
      ]);
      setPrograms(progData.items);
      setSchedule(schedData.items);
    } catch (err: any) {
      setError(err.message || 'Nepodařilo se načíst programy.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [eventId]);

  const handleSignup = async (programId: string) => {
    try {
      setError(null);
      setSuccessMsg(null);
      await signupProgram(eventId, programId);
      setSuccessMsg('Úspěšně přihlášeno na program!');
      await loadData();
    } catch (err: any) {
      if (err.code === 'REGISTRATION_NOT_COMPLETED') {
        setError('Registrace na akci není dokončena (čeká na skupinu nebo oddíl).');
      } else if (err.code === 'PROGRAM_SELECTION_CLOSED') {
        setError('Okno pro výběr programů je uzavřeno.');
      } else if (err.code === 'PROGRAM_TIME_CONFLICT') {
        setError('Časová kolize s jiným přihlášeným programem.');
      } else if (err.code === 'PROGRAM_FULL') {
        setError('Program je obsazen.');
      } else {
        setError(err.message || 'Přihlášení na program se nezdařilo.');
      }
    }
  };

  const handleUnsignup = async (programId: string) => {
    try {
      setError(null);
      setSuccessMsg(null);
      await unsignupProgram(eventId, programId);
      setSuccessMsg('Úspěšně odhlášeno z programu.');
      await loadData();
    } catch (err: any) {
      setError(err.message || 'Odhlášení se nezdařilo.');
    }
  };

  if (loading) return <div className="p-6 text-center text-gray-600">Načítám programy...</div>;

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center border-b pb-4">
        <div>
          <h2 className="text-2xl font-bold text-emerald-900">Programy akce</h2>
          <p className="text-sm text-gray-600">Prohlédněte si nabídku programů a sestavte si svůj harmonogram.</p>
        </div>
        <div className="flex space-x-2">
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
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border-l-4 border-red-500 p-4 text-red-700 text-sm" role="alert">
          {error}
        </div>
      )}

      {successMsg && (
        <div className="bg-emerald-50 border-l-4 border-emerald-500 p-4 text-emerald-700 text-sm" role="alert">
          {successMsg}
        </div>
      )}

      {activeTab === 'catalog' ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {programs.length === 0 ? (
            <p className="text-gray-500 col-span-full text-center py-8">Pro tuto akci zatím nejsou vytvořeny žádné programy.</p>
          ) : (
            programs.map((p) => {
              const isFull = p.freeSpots === 0;
              return (
                <div key={p.id} className="bg-white rounded-lg shadow border border-gray-200 p-5 flex flex-col justify-between">
                  <div>
                    <div className="flex justify-between items-start mb-2">
                      <h3 className="text-lg font-semibold text-gray-900">{p.name}</h3>
                      <span className={`text-xs px-2 py-1 rounded font-medium ${isFull ? 'bg-red-100 text-red-800' : 'bg-emerald-100 text-emerald-800'}`}>
                        {isFull ? 'Obsazeno' : `Volno: ${p.freeSpots} / ${p.capacity}`}
                      </span>
                    </div>
                    {p.description && <p className="text-sm text-gray-600 mb-4">{p.description}</p>}
                    <div className="space-y-1 text-xs text-gray-500 mb-4">
                      <p><strong>Místo:</strong> {p.location}</p>
                      <p><strong>Od:</strong> {new Date(p.startsAt).toLocaleString('cs-CZ')}</p>
                      <p><strong>Do:</strong> {new Date(p.endsAt).toLocaleString('cs-CZ')}</p>
                    </div>
                  </div>

                  <div>
                    {p.isSignedUp ? (
                      <button
                        onClick={() => handleUnsignup(p.id)}
                        className="w-full bg-amber-600 hover:bg-amber-700 text-white font-medium py-2 px-4 rounded text-sm transition"
                      >
                        Odhlásit se
                      </button>
                    ) : (
                      <button
                        onClick={() => handleSignup(p.id)}
                        disabled={isFull}
                        className={`w-full font-medium py-2 px-4 rounded text-sm transition ${isFull ? 'bg-gray-300 text-gray-500 cursor-not-allowed' : 'bg-emerald-600 hover:bg-emerald-700 text-white'}`}
                      >
                        {isFull ? 'Program je obsazen' : 'Přihlásit se'}
                      </button>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      ) : (
        <div className="bg-white shadow rounded-lg p-6">
          <h3 className="text-lg font-semibold text-gray-900 mb-4">Můj osobní harmonogram</h3>
          {schedule.length === 0 ? (
            <p className="text-gray-500 text-sm">Zatím nemáte zapsané žádné programy.</p>
          ) : (
            <div className="space-y-4">
              {schedule.map((item, idx) => (
                <div key={idx} className="border-l-4 border-emerald-600 pl-4 py-2 bg-gray-50 rounded-r-md">
                  <h4 className="font-semibold text-gray-900">{item.name}</h4>
                  <p className="text-xs text-gray-600"><strong>Místo:</strong> {item.location}</p>
                  <p className="text-xs text-gray-600">
                    {new Date(item.startsAt).toLocaleString('cs-CZ')} – {new Date(item.endsAt).toLocaleString('cs-CZ')}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
