// Doughnut — Tasks by Status
const statusData = document.getElementById('statusChart').dataset.values.split(',').map(Number);

new Chart(document.getElementById('statusChart'), {
    type: 'doughnut',
    data: {
        labels: ['To Do', 'In Progress', 'Done'],
        datasets: [{
            data: statusData,
            backgroundColor: [
                'rgba(108, 117, 125, 0.7)',  // grey  — todo
                'rgba(255, 193, 7, 0.7)',    // yellow — in_progress
                'rgba(40, 167, 69, 0.7)',    // green  — done
            ],
            borderColor: [
                'rgba(108, 117, 125, 1)',
                'rgba(255, 193, 7, 1)',
                'rgba(40, 167, 69, 1)',
            ],
            borderWidth: 1,
        }]
    },
    options: {
        responsive: true,
        plugins: {
            legend: { position: 'bottom' }
        }
    }
});

// Bar — Tasks by Priority
const priorityData = document.getElementById('priorityChart').dataset.values.split(',').map(Number);

new Chart(document.getElementById('priorityChart'), {
    type: 'bar',
    data: {
        labels: ['High', 'Medium', 'Low'],
        datasets: [{
            label: 'Number of Tasks',
            data: priorityData,
            backgroundColor: [
                'rgba(220, 53, 69, 0.7)',    // red    — high
                'rgba(255, 193, 7, 0.7)',    // yellow — medium
                'rgba(40, 167, 69, 0.7)',    // green  — low
            ],
            borderColor: [
                'rgba(220, 53, 69, 1)',
                'rgba(255, 193, 7, 1)',
                'rgba(40, 167, 69, 1)',
            ],
            borderWidth: 1,
            borderRadius: 6,
        }]
    },
    options: {
        responsive: true,
        scales: {
            y: {
                beginAtZero: true,
                ticks: { stepSize: 1 }
            }
        },
        plugins: {
            legend: { display: false }
        }
    }
});
