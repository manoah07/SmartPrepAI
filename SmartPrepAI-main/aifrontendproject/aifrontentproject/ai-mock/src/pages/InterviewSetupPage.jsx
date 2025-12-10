import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'react-toastify';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faSpinner } from '@fortawesome/free-solid-svg-icons';
import { GlobalContext } from '../components/utils/GlobalState';
import '../css/InterviewSetupPage.css';

function InterviewSetupPage() {
    const { updateGQtnGenerationData, setGValidInterview } = React.useContext(GlobalContext);
    const [jobInput, setJobInput] = useState('');
    const [isLoading, setIsLoading] = useState(false);
    const navigate = useNavigate();
    const serverURL = process.env.REACT_APP_SERVER_URL;

    const handleStartInterviewClick = async () => {
        const sendingInput = jobInput.trim();
        if (sendingInput.length > 0) {
            try {
                setIsLoading(true);
                const response = await axios.post(`${serverURL}/api/get-questions`, {
                    job_role: sendingInput,
                    experience_lvl: 'fresher',
                    
                });

                updateGQtnGenerationData(response.data.job_role, 'fresher', response.data.qtns);
                setGValidInterview(true);
                navigate('/interview');
            } catch (error) {
                toast.error(
                    error.response ? error.response.data.errorMsg : error.message || error,
                    { autoClose: 2000 }
                );
            } finally {
                setIsLoading(false);
            }
        } else {
            toast.error('Please provide a job title!', { autoClose: 2000 });
        }
    };

    const handleInputChange = (event) => {
        const inputValue = event.target.value;
        setJobInput(inputValue);
    };

    return (
        <div className="interview-page">
            <div className="interview-header">

                <h1 className="interview-title">AI DRIVEN MOCK INTERVIEW</h1>
            </div>
            <div className="interview-content">


                <div className="job-form-section">
                    <label className="job-form-label">Enter your job role</label>
                    <input
                        className="job-form-input"
                        type="text"
                        value={jobInput}
                        onChange={handleInputChange}
                        maxLength={35}
                        placeholder="Eg: Java Developer"
                        disabled={isLoading}
                    />
                    <button
                        className="job-form-button"
                        onClick={handleStartInterviewClick}
                        disabled={isLoading}
                    >
                        {isLoading ? (
                            <>
                                Preparing Interview <FontAwesomeIcon icon={faSpinner} spin />
                            </>
                        ) : (
                            'Start your interview'
                        )}
                    </button>
                </div>
                <div className="robot-section">
    <img src="/assets/robot3.png" alt="Robot" className="robot-image" />
    <div className="speech-cloud">Please enter your job role</div>
</div>
            </div>
        </div>
    );
}

export default InterviewSetupPage;
