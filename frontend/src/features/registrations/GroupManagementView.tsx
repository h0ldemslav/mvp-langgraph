import React, { useState, useEffect } from 'react';
import { useAuth } from '../auth/AuthContext';
import { getGroups, createGroup, joinGroup, removeGroupMember, GroupDetail } from '../../api/groups';
import { getEvents, EventItem } from '../../api/events';

interface GroupManagementViewProps {
  preselectedEventId?: string;
}

export function GroupManagementView({ preselectedEventId }: GroupManagementViewProps) {
  const { user } = useAuth();
  const [events, setEvents] = useState<EventItem[]>([]);
  const [selectedEventId, setSelectedEventId] = useState<string>(preselectedEventId || '');
  const [groups, setGroups] = useState<GroupDetail[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Create group form state
  const [newGroupName, setNewGroupName] = useState('');
  const [createError, setCreateError] = useState<string | null>(null);

  // Join group form state
  const [joinCode, setJoinCode] = useState('');
  const [joinError, setJoinError] = useState<string | null>(null);
  const [joinSuccess, setJoinSuccess] = useState<string | null>(null);

  // Confirm modal for member removal
  const [memberToRemove, setMemberToRemove] = useState<{ groupId: string; registrationId: string; name: string } | null>(null);

  useEffect(() => {
    getEvents().then((res) => {
      setEvents(res.items);
      if (!selectedEventId && res.items.length > 0) {
        setSelectedEventId(preselectedEventId || res.items[0].id);
      }
    });
  }, [preselectedEventId]);

  const loadGroups = () => {
    if (!selectedEventId || !user) return;
    setLoading(true);
    setError(null);
    getGroups(selectedEventId)
      .then((res) => {
        setGroups(res.items);
      })
      .catch(() => {
        setError('Nepodařilo se načíst skupiny.');
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadGroups();
  }, [selectedEventId, user]);

  const handleCreateGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreateError(null);
    try {
      await createGroup(selectedEventId, newGroupName);
      setNewGroupName('');
      loadGroups();
    } catch (err: any) {
      let msg = err.message || 'Založení skupiny se nezdařilo.';
      if (err.code === 'LEADER_MUST_BE_ADULT') {
        msg = 'Vedoucí oddílu/družiny musí být plnoletý.';
      } else if (err.code === 'ALREADY_HAS_GROUP') {
        msg = 'Již jste členem jiné skupiny.';
      } else if (err.status === 403 || err.message?.includes('group_leader') || err.message?.includes('oprávnění')) {
        msg = 'Pro založení skupiny musíte mít roli vedoucího skupiny (group_leader).';
      }
      setCreateError(msg);
    }
  };

  const handleJoinGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    setJoinError(null);
    setJoinSuccess(null);
    try {
      await joinGroup(selectedEventId, joinCode);
      setJoinCode('');
      setJoinSuccess('Úspěšně jste se připojili do skupiny!');
      loadGroups();
    } catch (err: any) {
      let msg = err.message || 'Připojení se nezdařilo.';
      if (err.code === 'GROUP_CODE_INVALID') {
        msg = 'Neplatný kód skupiny.';
      } else if (err.code === 'GROUP_FULL') {
        msg = 'Skupina je již plná (dosažena maximální velikost).';
      }
      setJoinError(msg);
    }
  };

  const confirmRemoveMember = async () => {
    if (!memberToRemove) return;
    try {
      await removeGroupMember(selectedEventId, memberToRemove.groupId, memberToRemove.registrationId);
      setMemberToRemove(null);
      loadGroups();
    } catch (err: any) {
      alert(err.message || 'Odebrání člena se nezdařilo');
    }
  };

  return (
    <div className="bg-white p-6 rounded-lg shadow-sm border border-gray-200 space-y-8">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
        <div>
          <h3 className="text-xl font-bold text-gray-900">Správa oddílů a skupin (US-F4)</h3>
          <p className="text-xs text-gray-600">Založení oddílu vedoucím nebo připojení účastníka pomocí 6místného kódu.</p>
        </div>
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

      {/* Join Group Section */}
      <div className="bg-amber-50 border border-amber-200 p-4 rounded-lg">
        <h4 className="font-bold text-amber-900 text-base mb-1">Připojit se do skupiny kódem (US-F4.2)</h4>
        <p className="text-xs text-amber-700 mb-3">Zadejte 6místný kód obdržený od vedoucího vašeho oddílu (např. nezletilí účastníci ve stavu „Čeká na skupinu“).</p>
        {joinError && <div className="mb-2 p-2 bg-red-100 text-red-700 text-xs rounded">{joinError}</div>}
        {joinSuccess && <div className="mb-2 p-2 bg-emerald-100 text-emerald-800 text-xs rounded">{joinSuccess}</div>}
        <form onSubmit={handleJoinGroup} className="flex gap-2 max-w-md">
          <input
            type="text"
            required
            maxLength={6}
            placeholder="6místný kód (např. A2B3C4)"
            value={joinCode}
            onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
            className="border border-gray-300 rounded px-3 py-2 text-sm uppercase tracking-widest font-mono flex-1"
          />
          <button type="submit" className="bg-amber-600 hover:bg-amber-700 text-white font-semibold px-4 py-2 rounded text-sm shadow">
            Připojit se
          </button>
        </form>
      </div>

      {/* Create Group Section (For group leaders) */}
      <div className="bg-emerald-50 border border-emerald-200 p-4 rounded-lg">
        <h4 className="font-bold text-emerald-950 text-base mb-1">Založit nový oddíl / skupinu (US-F4.1)</h4>
        <p className="text-xs text-emerald-800 mb-3">Pouze pro dospělé vedoucí s rolí group_leader.</p>
        {createError && <div className="mb-2 p-2 bg-red-100 text-red-700 text-xs rounded">{createError}</div>}
        <form onSubmit={handleCreateGroup} className="flex gap-2 max-w-md">
          <input
            type="text"
            required
            maxLength={100}
            placeholder="Název oddílu / družiny"
            value={newGroupName}
            onChange={(e) => setNewGroupName(e.target.value)}
            className="border border-gray-300 rounded px-3 py-2 text-sm flex-1"
          />
          <button type="submit" className="bg-emerald-600 hover:bg-emerald-700 text-white font-semibold px-4 py-2 rounded text-sm shadow">
            Založit skupinu
          </button>
        </form>
      </div>

      {/* Groups List & Members */}
      <div>
        <h4 className="font-bold text-gray-900 text-base mb-4">Seznam skupin a členů na akci</h4>
        {loading ? (
          <p className="text-gray-600 text-sm">Načítám skupiny...</p>
        ) : error ? (
          <p className="text-red-600 text-sm">{error}</p>
        ) : groups.length === 0 ? (
          <p className="text-gray-500 text-sm italic">Žádné skupiny v této akci.</p>
        ) : (
          <div className="space-y-6">
            {groups.map((group) => (
              <div key={group.id} className="border border-gray-200 rounded-lg p-5 bg-white shadow-sm">
                <div className="flex flex-col md:flex-row justify-between items-start md:items-center border-b pb-3 mb-4 gap-2">
                  <div>
                    <h5 className="font-extrabold text-lg text-emerald-900">{group.name}</h5>
                    <p className="text-xs text-gray-600">Vedoucí: <strong>{group.leaderName}</strong> | Počet členů: {group.memberCount}</p>
                  </div>
                  <div className="bg-amber-100 text-amber-900 px-3 py-1.5 rounded font-mono font-bold text-sm tracking-widest border border-amber-300">
                    Kód: {group.joinCode}
                  </div>
                </div>

                {group.members && group.members.length > 0 ? (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead>
                        <tr className="bg-gray-100 text-gray-700 text-xs uppercase">
                          <th className="p-2.5">Jméno a příjmení</th>
                          <th className="p-2.5">Kód registrace</th>
                          <th className="p-2.5">Věk k začátku akce</th>
                          <th className="p-2.5">Kategorie</th>
                          <th className="p-2.5 text-right">Akce</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-200">
                        {group.members.map((m) => (
                          <tr key={m.registrationId} className="hover:bg-gray-50">
                            <td className="p-2.5 font-medium text-gray-900">
                              {m.firstName} {m.lastName} {m.isLeader && <span className="ml-2 px-1.5 py-0.5 bg-emerald-100 text-emerald-800 rounded text-xs font-bold">Vedoucí</span>}
                            </td>
                            <td className="p-2.5 font-mono text-xs">{m.code}</td>
                            <td className="p-2.5">{m.ageAtEventStart} let</td>
                            <td className="p-2.5">
                              {m.isMinor ? (
                                <span className="px-2 py-0.5 bg-amber-100 text-amber-800 rounded text-xs font-semibold">Nezletilý</span>
                              ) : (
                                <span className="px-2 py-0.5 bg-blue-100 text-blue-800 rounded text-xs font-semibold">Dospělý</span>
                              )}
                            </td>
                            <td className="p-2.5 text-right">
                              {!m.isLeader && (
                                <button
                                  onClick={() => setMemberToRemove({ groupId: group.id, registrationId: m.registrationId, name: `${m.firstName} ${m.lastName}` })}
                                  className="text-red-600 hover:text-red-800 text-xs font-semibold px-2 py-1 bg-red-50 hover:bg-red-100 rounded transition"
                                >
                                  Odebrat ze skupiny
                                </button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="text-gray-500 text-xs italic">Žádní členové ve skupině.</p>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Confirmation Modal for member removal */}
      {memberToRemove && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-lg p-6 max-w-md w-full shadow-xl">
            <h4 className="text-lg font-bold text-gray-900 mb-2">Potvrzení odebrání člena</h4>
            <p className="text-sm text-gray-600 mb-6">
              Opravdu chcete odebrat člena <strong>{memberToRemove.name}</strong> ze skupiny? (Nezletilý člen přejde do stavu čekání na skupinu).
            </p>
            <div className="flex justify-end space-x-3">
              <button
                onClick={() => setMemberToRemove(null)}
                className="px-4 py-2 border border-gray-300 rounded text-gray-700 hover:bg-gray-50 text-sm"
              >
                Zrušit
              </button>
              <button
                onClick={confirmRemoveMember}
                className="px-4 py-2 bg-red-600 text-white rounded hover:bg-red-700 font-semibold text-sm shadow"
              >
                Odebrat
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
