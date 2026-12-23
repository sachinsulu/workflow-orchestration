const ctx = document.getElementById('taskChart').getContext('2d');
new Chart(ctx, {
  type: 'pie',
  data: {
    labels: ['Pending', 'Completed'],
    datasets: [{
      label: 'Task Status',
      data: document.getElementById('taskChart').dataset.values.split(',').map(Number),
      backgroundColor: [
        'rgba(255, 193, 7, 0.6)',   // soft yellow
        'rgba(40, 167, 69, 0.6)'    // soft green
      ],
      borderColor: [
        'rgba(255, 193, 7, 1)',
        'rgba(40, 167, 69, 1)'
      ],
      borderWidth: 1
    }]
  },
  options: {
    responsive: true,
    plugins: {
      legend: {
        position: 'bottom',
        labels: {
          boxWidth: 12,
          padding: 20
        }
      }
    }
  }
});
