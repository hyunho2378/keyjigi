import React from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { cssText } from './tokens.js';
import App from './App.jsx';
import { StoreProvider } from './store.jsx';
import { LiveProvider } from './live.jsx';
import './styles.css';

// 토큰(tokens.js, KnotPad 값)을 CSS 변수로 심는다. 테마는 KnotPad 처럼 html 의 light 클래스로 바꾼다
const tag = document.createElement('style');
tag.textContent = cssText();
document.head.prepend(tag);
document.documentElement.classList.toggle('light', localStorage.getItem('kj-theme') === 'light');

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <StoreProvider>
        <LiveProvider>
          <App />
        </LiveProvider>
      </StoreProvider>
    </BrowserRouter>
  </React.StrictMode>,
);
