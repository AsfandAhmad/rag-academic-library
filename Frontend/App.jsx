import { lazy } from 'react';
import { BrowserRouter, Routes, Route, Navigate, Outlet } from 'react-router-dom';
import { SiteProvider } from './src/context/SiteContext';
import { ThemeProvider } from './src/context/ThemeContext';
import { AuthProvider, useAuth } from './src/context/AuthContext';
import { ChatProvider } from './src/context/ChatContext';
import Layout from './src/components/Layout';
import SignIn from './src/pages/SignIn';
import Home from './src/pages/Home';

const Chat = lazy(() => import('./src/pages/Chat'));
const Library = lazy(() => import('./src/pages/Library'));
const Upload = lazy(() => import('./src/pages/Upload'));
const SavedChats = lazy(() => import('./src/pages/SavedChats'));
const SavedChat = lazy(() => import('./src/pages/SavedChat'));
const Settings = lazy(() => import('./src/pages/Settings'));
const Admin = lazy(() => import('./src/pages/Admin'));
const Read = lazy(() => import('./src/pages/Read'));
const NotFound = lazy(() => import('./src/pages/NotFound'));

function Start() {
  const { signedIn } = useAuth();
  return <Navigate to={signedIn ? '/dashboard' : '/login'} replace />;
}

function MembersOnly() {
  const { signedIn } = useAuth();
  return signedIn ? <Outlet /> : <Navigate to="/login" replace />;
}

function AdminsOnly() {
  const { user } = useAuth();
  return user?.role === 'admin' ? <Outlet /> : <NotFound />;
}

export default function App() {
  return (
    <SiteProvider>
    <ThemeProvider>
      <AuthProvider>
        <ChatProvider>
          <BrowserRouter>
            <Routes>
              <Route element={<Layout />}>
                <Route index element={<Start />} />
                <Route path="/login" element={<SignIn />} />
                <Route element={<MembersOnly />}>
                  <Route path="/dashboard" element={<Home />} />
                  <Route path="/chat" element={<Chat />} />
                  <Route path="/library" element={<Library />} />
                  <Route path="/upload" element={<Upload />} />
                  <Route path="/saved" element={<SavedChats />} />
                  <Route path="/saved/:id" element={<SavedChat />} />
                  <Route path="/settings" element={<Settings />} />
                  <Route element={<AdminsOnly />}><Route path="/admin" element={<Admin />} /></Route>
                  <Route path="/read/:docId" element={<Read />} />
                </Route>
                <Route path="*" element={<NotFound />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </ChatProvider>
      </AuthProvider>
    </ThemeProvider>
    </SiteProvider>
  );
}
