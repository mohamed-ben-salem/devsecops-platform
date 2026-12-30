import React from 'react';
import ReactDOM from 'react-dom/client';
import { App as AntApp, ConfigProvider } from 'antd';
import { MotionConfig } from 'motion/react';
import App from './App.jsx';
import { themeConfig } from './theme.js';
import './styles.css';

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ConfigProvider theme={themeConfig}>
      <AntApp>
        <MotionConfig reducedMotion="user">
          <App />
        </MotionConfig>
      </AntApp>
    </ConfigProvider>
  </React.StrictMode>
);
