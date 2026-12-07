import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import { ReviewerAccess } from './components/ReviewerAccess'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ReviewerAccess />
  </StrictMode>,
)
