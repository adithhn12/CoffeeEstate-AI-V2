import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { Layout } from './components/Layout';
import { Dashboard } from './pages/Dashboard';
import { EstateSections } from './pages/EstateSections';
import { SectionDetails } from './pages/SectionDetails';
import { RipenessAnalysis } from './pages/RipenessAnalysis';
import { RipenessAnalytics } from './pages/RipenessAnalytics';
import { LabourOptimisation } from './pages/LabourOptimisation';
import { HarvestOperations } from './pages/HarvestOperations';
import { WorkerManagement } from './pages/WorkerManagement';
import { ReportsHistory } from './pages/ReportsHistory';
import { SettingsModel } from './pages/SettingsModel';
import { AppSettingsPage } from './pages/AppSettingsPage';

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Layout />}>
            <Route index element={<Dashboard />} />
            <Route path="dashboard" element={<Dashboard />} />
            <Route path="estate" element={<EstateSections />} />
            <Route path="estate/sections/:id" element={<SectionDetails />} />
            <Route path="analysis" element={<RipenessAnalysis />} />
            <Route path="analytics" element={<RipenessAnalytics />} />
            <Route path="labour" element={<LabourOptimisation />} />
            <Route path="harvest" element={<HarvestOperations />} />
            <Route path="workers" element={<WorkerManagement />} />
            <Route path="reports" element={<ReportsHistory />} />
            <Route path="status" element={<SettingsModel />} />
            <Route path="settings" element={<SettingsModel />} />
            <Route path="app-settings" element={<AppSettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
};

export default App;
