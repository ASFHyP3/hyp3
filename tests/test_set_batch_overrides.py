import pytest

from set_batch_overrides import (
    AUTORIFT_MEMORY_8GB,
    AUTORIFT_MEMORY_16GB,
    AUTORIFT_MEMORY_32GB,
    INSAR_ISCE_BURST_MEMORY_8G,
    INSAR_ISCE_BURST_MEMORY_16G,
    INSAR_ISCE_BURST_MEMORY_32G,
    INSAR_ISCE_BURST_MEMORY_64G,
    INSAR_ISCE_BURST_MEMORY_128G,
    RTC_GAMMA_10M_MEMORY,
    WATER_MAP_10M_MEMORY,
    get_granules,
    get_vcpus_from_memory,
    lambda_handler,
)


def mock_insar_isce_burst_job(looks: str, bursts: int) -> dict:
    return {
        'job_type': 'INSAR_ISCE_MULTI_BURST',
        'job_parameters': {
            'looks': looks,
            'reference': ['foo' for _ in range(bursts)],
        },
    }


def test_set_batch_overrides_default():
    assert (
        lambda_handler(
            {
                'job_type': 'foo',
                'job_parameters': {},
            },
            None,
        )
        == {}
    )


def test_set_batch_overrides_insar_isce_burst_5x1():
    assert lambda_handler(mock_insar_isce_burst_job('5x1', bursts=1), None) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': INSAR_ISCE_BURST_MEMORY_8G,
            }
        ],
        'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '1'}],
    }
    for n in range(2, 4):
        assert lambda_handler(mock_insar_isce_burst_job('5x1', bursts=n), None) == {
            'ResourceRequirements': [
                {
                    'Type': 'MEMORY',
                    'Value': INSAR_ISCE_BURST_MEMORY_16G,
                }
            ],
            'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '2'}],
        }
    for n in range(4, 11):
        assert lambda_handler(mock_insar_isce_burst_job('5x1', bursts=n), None) == {
            'ResourceRequirements': [
                {
                    'Type': 'MEMORY',
                    'Value': INSAR_ISCE_BURST_MEMORY_32G,
                }
            ],
            'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '4'}],
        }
    for n in range(11, 25):
        assert lambda_handler(mock_insar_isce_burst_job('5x1', bursts=n), None) == {
            'ResourceRequirements': [
                {
                    'Type': 'MEMORY',
                    'Value': INSAR_ISCE_BURST_MEMORY_64G,
                }
            ],
            'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '8'}],
        }
    for n in range(25, 31):
        assert lambda_handler(mock_insar_isce_burst_job('5x1', bursts=n), None) == {
            'ResourceRequirements': [
                {
                    'Type': 'MEMORY',
                    'Value': INSAR_ISCE_BURST_MEMORY_128G,
                }
            ],
            'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '16'}],
        }


def test_set_batch_overrides_insar_isce_burst_10x2():
    for n in range(1, 8):
        assert lambda_handler(mock_insar_isce_burst_job('10x2', bursts=n), None) == {
            'ResourceRequirements': [
                {
                    'Type': 'MEMORY',
                    'Value': INSAR_ISCE_BURST_MEMORY_8G,
                }
            ],
            'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '1'}],
        }
    for n in range(8, 21):
        assert lambda_handler(mock_insar_isce_burst_job('10x2', bursts=n), None) == {
            'ResourceRequirements': [
                {
                    'Type': 'MEMORY',
                    'Value': INSAR_ISCE_BURST_MEMORY_16G,
                }
            ],
            'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '2'}],
        }
    for n in range(21, 31):
        assert lambda_handler(mock_insar_isce_burst_job('10x2', bursts=n), None) == {
            'ResourceRequirements': [
                {
                    'Type': 'MEMORY',
                    'Value': INSAR_ISCE_BURST_MEMORY_32G,
                }
            ],
            'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '4'}],
        }


def test_set_batch_overrides_insar_isce_burst_20x4():
    for n in range(1, 13):
        assert lambda_handler(mock_insar_isce_burst_job('20x4', bursts=n), None) == {
            'ResourceRequirements': [
                {
                    'Type': 'MEMORY',
                    'Value': INSAR_ISCE_BURST_MEMORY_8G,
                }
            ],
            'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '1'}],
        }
    for n in range(13, 31):
        assert lambda_handler(mock_insar_isce_burst_job('20x4', bursts=n), None) == {
            'ResourceRequirements': [
                {
                    'Type': 'MEMORY',
                    'Value': INSAR_ISCE_BURST_MEMORY_16G,
                }
            ],
            'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '2'}],
        }


def test_set_batch_overrides_insar_isce_burst_value_error():
    with pytest.raises(ValueError, match=r'^No memory value for.*'):
        lambda_handler(mock_insar_isce_burst_job('20x4', bursts=31), None)

    with pytest.raises(ValueError, match=r'^No memory value for.*'):
        lambda_handler(mock_insar_isce_burst_job('foo', bursts=1), None)


def test_set_batch_overrides_autorift_nisar():
    assert lambda_handler(
        {
            'job_type': 'AUTORIFT',
            'job_parameters': {'granules': ['NISAR_']},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': AUTORIFT_MEMORY_16GB,
            }
        ],
        'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '2'}],
    }

    assert lambda_handler(
        {
            'job_type': 'AUTORIFT_JULIA',
            'job_parameters': {'granules': ['NISAR_']},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': AUTORIFT_MEMORY_32GB,
            }
        ],
        'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '4'}],
    }


def test_set_batch_overrides_autorift_s1():
    assert lambda_handler(
        {
            'job_type': 'AUTORIFT',
            'job_parameters': {'granules': ['S1A_']},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': AUTORIFT_MEMORY_16GB,
            }
        ],
        'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '2'}],
    }

    assert lambda_handler(
        {
            'job_type': 'AUTORIFT_JULIA',
            'job_parameters': {'granules': ['S1A_']},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': AUTORIFT_MEMORY_16GB,
            }
        ],
        'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '2'}],
    }


def test_set_batch_overrides_autorift_s2():
    assert lambda_handler(
        {
            'job_type': 'AUTORIFT',
            'job_parameters': {'granules': ['S2B_']},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': AUTORIFT_MEMORY_8GB,
            }
        ],
        'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '1'}],
    }

    assert lambda_handler(
        {
            'job_type': 'AUTORIFT',
            'job_parameters': {
                'reference': ['S2A_1', 'S2A_2', 'S2A_3', 'S2A_4', 'S2A_5'],
                'secondary': ['S2B_1'],
            },
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': AUTORIFT_MEMORY_16GB,
            }
        ],
        'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '2'}],
    }

    assert lambda_handler(
        {
            'job_type': 'AUTORIFT_JULIA',
            'job_parameters': {'granules': ['S2B_']},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': AUTORIFT_MEMORY_8GB,
            }
        ],
        'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '1'}],
    }

    assert lambda_handler(
        {
            'job_type': 'AUTORIFT_JULIA',
            'job_parameters': {
                'reference': ['S2A_1', 'S2A_2', 'S2A_3', 'S2A_4', 'S2A_5'],
                'secondary': ['S2B_1'],
            },
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': AUTORIFT_MEMORY_8GB,
            }
        ],
        'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '1'}],
    }


def test_set_batch_overrides_autorift_landsat():
    assert lambda_handler(
        {
            'job_type': 'AUTORIFT',
            'job_parameters': {'granules': ['LC08_']},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': AUTORIFT_MEMORY_16GB,
            }
        ],
        'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '2'}],
    }


def test_set_batch_overrides_rtc_gamma_10m():
    assert lambda_handler(
        {
            'job_type': 'RTC_GAMMA',
            'job_parameters': {'resolution': 10},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': RTC_GAMMA_10M_MEMORY,
            }
        ]
    }
    assert lambda_handler(
        {
            'job_type': 'RTC_GAMMA',
            'job_parameters': {'resolution': 20},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': RTC_GAMMA_10M_MEMORY,
            }
        ]
    }


def test_set_batch_overrides_insar_gamma():
    assert lambda_handler(
        {
            'job_type': 'INSAR_GAMMA',
            'job_parameters': {'looks': '10x2'},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': '31500',
            }
        ],
        'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '4'}],
    }


    assert lambda_handler(
        {
            'job_type': 'INSAR_GAMMA',
            'job_parameters': {'looks': '20x4'},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': '15500',
            }
        ],
        'Environment': [{'Name': 'OMP_NUM_THREADS', 'Value': '2'}],
    }


def test_set_batch_overrides_water_map_10m():
    assert lambda_handler(
        {
            'job_type': 'WATER_MAP',
            'job_parameters': {'resolution': 10},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': WATER_MAP_10M_MEMORY,
            }
        ]
    }
    assert lambda_handler(
        {
            'job_type': 'WATER_MAP',
            'job_parameters': {'resolution': 20},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': WATER_MAP_10M_MEMORY,
            }
        ]
    }
    assert lambda_handler(
        {
            'job_type': 'WATER_MAP_EQ',
            'job_parameters': {'resolution': 10},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': WATER_MAP_10M_MEMORY,
            }
        ]
    }
    assert lambda_handler(
        {
            'job_type': 'WATER_MAP_EQ',
            'job_parameters': {'resolution': 20},
        },
        None,
    ) == {
        'ResourceRequirements': [
            {
                'Type': 'MEMORY',
                'Value': WATER_MAP_10M_MEMORY,
            }
        ]
    }


@pytest.mark.parametrize(
    'job_parameters,expected',
    [
        ({'granules': []}, []),
        ({'granules': ['A', 'B']}, ['A', 'B']),
        ({'reference': ['C', 'D']}, ['C', 'D']),
        ({'reference': ['C', 'D'], 'secondary': ['E', 'F']}, ['C', 'D', 'E', 'F']),
        ({'secondary': []}, []),
        ({}, []),
        ({'granules': None}, []),
        ({'reference': None, 'secondary': None}, []),
    ],
)
def test_get_granules(job_parameters, expected):
    assert get_granules(job_parameters) == expected


def test_get_vcpus_from_memory():
    assert get_vcpus_from_memory('7875') == '1'
    assert get_vcpus_from_memory('8000') == '1'
    assert get_vcpus_from_memory('8001') == '2'

    assert get_vcpus_from_memory('6580', mibs_per_vcpu=4000) == '2'
    assert get_vcpus_from_memory('8001', mibs_per_vcpu=4000) == '3'

    assert get_vcpus_from_memory('1') == '1'
    assert get_vcpus_from_memory('127500') == '16'
