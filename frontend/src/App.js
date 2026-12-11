import Dashboard from "./components/dashboard/Dashboard";
import { Toaster } from "sonner";

function App() {
  return (
    <div className="min-h-screen bg-background text-foreground">
      <Toaster position="top-right" richColors />
      <Dashboard />
    </div>
  );
}

export default App;
