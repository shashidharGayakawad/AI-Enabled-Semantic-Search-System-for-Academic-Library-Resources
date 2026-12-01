import React from 'react';

const NoteModal = ({ note, onClose }) => {
    if (!note) return null;

    return (
        <div className="modal-overlay" onClick={onClose}>
            <div className="modal-content" onClick={(e) => e.stopPropagation()}>
                <button className="modal-close-btn" onClick={onClose}>&times;</button>

                <div className="modal-header">
                    <h2>{note.title}</h2>
                    <span className="similarity-badge">
                        {Math.round(note.similarity * 100)}% Match
                    </span>
                </div>

                <div className="modal-body">
                    <p className="note-content-full">{note.content}</p>
                </div>

                <div className="modal-footer">
                    <span className="note-date">
                        Created: {new Date(note.created_at).toLocaleString()}
                    </span>
                </div>
            </div>
        </div>
    );
};

export default NoteModal;
