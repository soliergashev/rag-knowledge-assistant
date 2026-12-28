import { useCallback, useEffect, useState } from 'react';
import { api } from '../lib/api';
import type { ChatModel } from '../types/api';

const STORAGE_KEY = 'chat-model';

/** The models offered by the server, and the one this browser last chose. */
export function useModels() {
  const [models, setModels] = useState<ChatModel[]>([]);
  const [chosen, setChosen] = useState(() => localStorage.getItem(STORAGE_KEY));

  const refresh = useCallback(() => {
    // Without the list the menu stays hidden and the server's default is used.
    api.listModels().then(setModels, () => {});
  }, []);
  useEffect(refresh, [refresh]);

  const choose = (id: string) => {
    localStorage.setItem(STORAGE_KEY, id);
    setChosen(id);
  };

  // A local choice is kept while its server is down: falling back to a cloud
  // model without asking could send private questions to it.
  const model = models.find((m) => m.id === chosen) ?? models[0];
  return { models, model, choose, refresh };
}
