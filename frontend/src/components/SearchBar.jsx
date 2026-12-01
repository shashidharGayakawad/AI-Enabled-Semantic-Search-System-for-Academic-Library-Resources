import React, { useState } from 'react';

const SearchBar = ({ onSearch }) => {
    const [query, setQuery] = useState('');

    const handleSubmit = (e) => {
        e.preventDefault();
        onSearch(query);
    };

    return (
        <div className="search-container">
            <form onSubmit={handleSubmit} style={{ display: 'flex', width: '100%', gap: '1rem' }}>
                <input
                    type="text"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    className="search-input"
                    placeholder="Search notes semantically..."
                />
                <button
                    type="submit"
                    className="search-btn"
                >
                    Search
                </button>
            </form>
        </div>
    );
};

export default SearchBar;
