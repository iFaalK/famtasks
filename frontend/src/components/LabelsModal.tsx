import React, { useState } from 'react';
import { Trash2, X } from 'lucide-react';
import { ApiError } from '../api/client';
import { tasksApi } from '../api/tasks';
import type { Label } from '../api/types';

interface Props {
  labels: Label[];
  onClose: () => void;
  onChanged: () => void;
}

export const LabelsModal: React.FC<Props> = ({ labels, onClose, onChanged }) => {
  const [name, setName] = useState('');
  const [color, setColor] = useState('#6d28d9');
  const [error, setError] = useState<string | null>(null);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await tasksApi.createLabel({ name: name.trim(), color });
      setName('');
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не вдалося створити мітку');
    }
  };

  const handleDelete = async (id: string) => {
    setError(null);
    try {
      await tasksApi.deleteLabel(id);
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не вдалося видалити мітку');
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>Мітки сім&apos;ї</h2>
          <button type="button" className="icon-btn" onClick={onClose}>
            <X size={18} />
          </button>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleCreate} className="row-form">
          <input
            type="text"
            required
            placeholder="Назва мітки"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <input type="color" value={color} onChange={(e) => setColor(e.target.value)} />
          <button type="submit" className="btn btn-primary">
            Додати
          </button>
        </form>

        <div className="labels-list">
          {labels.length === 0 && <p className="text-muted">Поки що немає міток</p>}
          {labels.map((lbl) => (
            <div key={lbl.id} className="label-row">
              <span className="label-chip" style={{ backgroundColor: lbl.color }}>
                {lbl.name}
              </span>
              <button
                type="button"
                className="icon-btn text-danger"
                onClick={() => handleDelete(lbl.id)}
              >
                <Trash2 size={15} />
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
